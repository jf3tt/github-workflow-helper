from conftest import at

from octopet.github import Job
from octopet.tracking import Performance, RunTransitions, awaits_approval, result_mood


def test_first_poll_reports_nothing_then_reports_changes(make_run):
    transitions = RunTransitions()
    run = make_run(status="in_progress")
    assert transitions.changes("o/r", [run]) == []
    done = make_run(status="completed", conclusion="failure")
    assert transitions.changes("o/r", [done]) == [(done, "in_progress")]


def test_new_runs_are_reported_only_when_newer_than_seen(make_run):
    transitions = RunTransitions()
    transitions.changes("o/r", [make_run(id=1, created=at(12))])
    newer = make_run(id=2, created=at(13))
    older = make_run(id=3, created=at(11))
    assert transitions.changes("o/r", [newer, older]) == [(newer, None)]


def test_rerun_reports_without_a_prior_status(make_run):
    transitions = RunTransitions()
    transitions.changes("o/r", [make_run(id=1)])
    rerun = make_run(id=1, attempt=2, status="queued", started=at(14))
    assert transitions.changes("o/r", [rerun]) == [(rerun, None)]


def test_approval_needs_waiting_jobs_and_none_running(make_run):
    assert awaits_approval(make_run(status="waiting"))
    assert awaits_approval(make_run(status="in_progress", jobs=(Job("deploy", "waiting"),)))
    assert not awaits_approval(make_run(status="in_progress",
                                        jobs=(Job("deploy", "waiting"), Job("build", "in_progress"))))


def test_result_moods(make_run):
    assert result_mood(make_run(conclusion="success")) == "success"
    assert result_mood(make_run(conclusion="timed_out")) == "failure"
    assert result_mood(make_run(conclusion="action_required")) == "failure"
    assert result_mood(make_run(conclusion="cancelled")) == "cancelled"
    assert result_mood(make_run(conclusion="skipped")) == "cancelled"


def play(performance, runs):
    active = [run for run in runs if run.active]
    return performance.update(active, runs)


def test_moods_while_runs_are_active(make_run):
    performance = Performance()
    assert play(performance, [make_run(status="queued")]).mood == "waiting"
    assert play(performance, [make_run(status="in_progress")]).mood == "piano"
    both = [make_run(id=1, status="in_progress"), make_run(id=2, status="in_progress")]
    assert play(performance, both).mood == "ensemble"
    assert play(performance, [make_run(status="waiting")]).mood == "approval"


def test_moods_without_runs():
    assert Performance().update([], [], error="network").mood == "sleep"
    assert Performance().update([], [], signed_in=False).mood == "auth"
    assert Performance().update([], []).mood == "idle"


def test_finale_after_every_run_succeeds(make_run):
    performance = Performance()
    play(performance, [make_run(id=1, status="in_progress"), make_run(id=2, status="in_progress")])
    stage = play(performance, [make_run(id=1), make_run(id=2, status="in_progress")])
    assert stage.reaction == ""
    stage = play(performance, [make_run(id=1), make_run(id=2)])
    assert (stage.mood, stage.reaction) == ("success", "finale")
    assert play(performance, [make_run(id=1), make_run(id=2)]).reaction == ""


def test_wrong_note_when_one_fails_while_another_plays(make_run):
    performance = Performance()
    play(performance, [make_run(id=1, status="in_progress"), make_run(id=2, status="in_progress")])
    stage = play(performance, [make_run(id=1, conclusion="failure"), make_run(id=2, status="in_progress")])
    assert (stage.mood, stage.reaction) == ("piano", "wrong_note")
    stage = play(performance, [make_run(id=1, conclusion="failure"), make_run(id=2)])
    assert stage.reaction == ""  # no finale after a failure


def test_finale_ignores_runs_that_stopped_being_tracked(make_run):
    performance = Performance()
    play(performance, [make_run(id=1, status="in_progress"), make_run(id=2, status="in_progress")])
    stage = play(performance, [make_run(id=1)])  # run 2 vanished before finishing
    assert stage.reaction == "finale"


def test_no_finale_when_nothing_was_seen_finishing(make_run):
    performance = Performance()
    play(performance, [make_run(id=1, status="in_progress")])
    assert play(performance, []).reaction == ""


def test_latest_result_decides_the_mood(make_run):
    runs = [make_run(id=1, conclusion="failure", updated=at(12, 30)),
            make_run(id=2, conclusion="cancelled", updated=at(12, 10))]
    assert play(Performance(), runs).mood == "failure"
