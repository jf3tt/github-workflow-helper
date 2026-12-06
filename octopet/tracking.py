"""Turn polled workflow runs into notifications and the pet's mood, without Qt."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .github import Run, RunKey, activity_order, run_order

# Conclusions where the run stopped without a verdict on the code.
STOPPED = ("cancelled", "skipped", "stale", "neutral")


def run_state(run: Run) -> tuple[int, str, str | None]:
    return run.attempt, run.status, run.conclusion


class RunTransitions:
    def __init__(self):
        self._states: dict[str, dict[int, tuple[int, str, str | None]]] = {}
        self._latest: dict[str, tuple[datetime, int]] = {}

    def retain(self, watched: list[str]):
        for repo in self._states.keys() - set(watched):
            del self._states[repo]
            self._latest.pop(repo, None)

    def changes(self, repo: str, runs: list[Run]) -> list[tuple[Run, str | None]]:
        previous = self._states.get(repo)
        newest = self._latest.get(repo)
        changes = []
        for run in sorted(runs, key=run_order):
            if previous is None:
                continue
            old = previous.get(run.id)
            if old is not None and old != run_state(run):
                prior_status = (old[2] or old[1]) if old[0] == run.attempt else None
                changes.append((run, prior_status))
            elif old is None and (newest is None or run_order(run) > newest):
                changes.append((run, None))
        self._states[repo] = {run.id: run_state(run) for run in runs}
        if runs:
            self._latest[repo] = max(filter(None, (newest, max(map(run_order, runs)))))
        return changes


def awaits_approval(run: Run) -> bool:
    jobs = run.jobs or ()
    return run.status == "waiting" or (
        any(job.status == "waiting" for job in jobs) and not any(job.status == "in_progress" for job in jobs)
    )


def result_mood(run: Run) -> str:
    """The mood a finished run shows on the pet and on its card."""
    if run.failed or run.conclusion == "action_required":
        return "failure"
    if run.conclusion == "success":
        return "success"
    if run.conclusion in STOPPED:
        return "cancelled"
    return "idle"


@dataclass(frozen=True)
class Stage:
    mood: str
    reaction: str = ""


class Performance:
    """Follow one set of overlapping workflows from the first start to the last finish.

    The pet plays while runs are active, winces when one fails while others
    keep playing, and bows when every run it saw finish succeeded.
    """

    def __init__(self):
        self._episode: dict[RunKey, str | None] = {}

    def reset(self):
        self._episode.clear()

    def update(self, active: list[Run], runs: list[Run], error: str = "", signed_in: bool = True) -> Stage:
        approval = {run.key for run in active if awaits_approval(run)}
        running = sum(run.status == "in_progress" and run.key not in approval for run in active)
        reaction = ""
        for run in runs:
            if run.key in self._episode and not run.active:
                if self._episode[run.key] is None and run.failed and running:
                    reaction = "wrong_note"
                self._episode[run.key] = run.conclusion or run.status
        for run in active:
            self._episode.setdefault(run.key, None)
        if not active and self._episode:
            # Runs that stopped being tracked before finishing (deleted, or their
            # repository is no longer watched) have no result to judge.
            finished = [conclusion for conclusion in self._episode.values() if conclusion is not None]
            if finished and all(conclusion == "success" for conclusion in finished):
                reaction = "finale"
            self._episode.clear()

        latest = max(runs, key=activity_order, default=None)
        if running:
            mood = "ensemble" if running > 1 else "piano"
        elif approval:
            mood = "approval"
        elif active:
            mood = "waiting"
        elif latest is None:
            mood = "sleep" if error else "idle" if signed_in else "auth"
        else:
            mood = result_mood(latest)
        return Stage(mood, reaction)
