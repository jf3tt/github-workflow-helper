import time
import urllib.error

import pytest
from conftest import at

from octopet import github
from octopet.github import (
    ACTIVE_STATUSES,
    CACHE_POLLS,
    SUPPLEMENTAL_EVERY,
    GitHubClient,
    GitHubError,
    Job,
    RateLimited,
    active_run,
    activity_order,
    run_order,
)


def record(id, status="completed", conclusion="success", attempt=1, created="2026-01-01T12:00:00Z",
           started=None, updated=None):
    return {"id": id, "name": "ci", "status": status, "conclusion": conclusion, "run_attempt": attempt,
            "created_at": created, "run_started_at": started or created, "updated_at": updated or started or created}


class FakeClient(GitHubClient):
    """Serve canned responses instead of calling GitHub."""

    def __init__(self, responses=None, token="token"):
        super().__init__(token)
        self.responses = responses or {}
        self.calls = []

    def _get(self, path):
        self.calls.append(path)
        self._used[github.API + path] = self._polls
        response = self.responses.get(path, {"workflow_runs": []})
        if isinstance(response, Exception):
            raise response
        return response


def test_reruns_rank_by_their_start_not_by_their_last_update(make_run):
    first = make_run(id=1, created=at(12), updated=at(12, 20))
    rerun = make_run(id=0, attempt=2, created=at(9), started=at(12, 5), updated=at(12, 50))
    assert max([first, rerun], key=run_order) is rerun
    rerun.updated = at(13)
    assert max([first, rerun], key=run_order) is rerun  # stable while it keeps updating


def test_latest_result_is_the_most_recent_change(make_run):
    failed = make_run(id=1, conclusion="failure", created=at(12), updated=at(12, 20))
    rerun = make_run(id=0, attempt=2, created=at(9), started=at(12, 5), updated=at(12, 10))
    assert max([failed, rerun], key=activity_order) is failed


def test_active_run_prefers_running_over_queued(make_run):
    queued = make_run(id=2, status="queued", created=at(13))
    running = make_run(id=1, status="in_progress", created=at(12))
    assert active_run([queued, running]) is running
    assert active_run([queued, running], hidden={running.key}) is queued


def test_watched_runs_finds_older_reruns_in_every_active_status():
    rerun = record(7, status="waiting", conclusion=None, attempt=2, created="2025-12-01T00:00:00Z")
    client = FakeClient({"/repos/o/r/actions/runs?per_page=100&status=waiting": {"workflow_runs": [rerun]}})
    runs = client.watched_runs("o/r")
    assert [run.id for run in runs] == [7]
    queried = {call.rsplit("=", 1)[1] for call in client.calls if "status=" in call}
    assert queried == set(ACTIVE_STATUSES)


def test_supplemental_queries_run_every_few_polls():
    client = FakeClient()
    counts = []
    for _ in range(SUPPLEMENTAL_EVERY * 2):
        client.calls.clear()
        client.watched_runs("o/r")
        counts.append(sum("status=" in call for call in client.calls))
        client.finish_poll()
    assert counts.count(len(ACTIVE_STATUSES)) == 2
    assert counts.count(0) == SUPPLEMENTAL_EVERY * 2 - 2


def test_previously_active_run_is_fetched_until_it_completes():
    active = record(5, status="in_progress", conclusion=None)
    client = FakeClient({"/repos/o/r/actions/runs?per_page=10": {"workflow_runs": [active]}})
    client.watched_runs("o/r")
    client.finish_poll()
    client.responses = {"/repos/o/r/actions/runs/5": record(5)}
    runs = client.watched_runs("o/r")
    assert [(run.id, run.active) for run in runs] == [(5, False)]
    client.finish_poll()
    client.calls.clear()
    client.watched_runs("o/r")
    assert "/repos/o/r/actions/runs/5" not in client.calls


def test_deleted_run_stops_being_tracked():
    active = record(5, status="in_progress", conclusion=None)
    client = FakeClient({"/repos/o/r/actions/runs?per_page=10": {"workflow_runs": [active]}})
    client.watched_runs("o/r")
    client.responses = {"/repos/o/r/actions/runs/5": GitHubError("not found: /repos/o/r/actions/runs/5")}
    client.watched_runs("o/r")
    assert client._active["o/r"] == set()


def test_unused_responses_are_dropped_after_a_few_polls():
    client = GitHubClient("token")
    url = github.API + "/repos/o/r/actions/runs/5"
    client._cache[url], client._etag[url], client._used[url] = {}, "etag", 0
    for _ in range(CACHE_POLLS - 1):
        client.finish_poll()
    assert url in client._cache
    client.finish_poll()
    assert url not in client._cache and url not in client._etag


def test_jobs_are_reused_while_the_run_is_unchanged(make_run, monkeypatch):
    client = GitHubClient("token")
    fetched = []
    monkeypatch.setattr(client, "_fetch_jobs", lambda run: fetched.append(run.id) or (Job("build", "in_progress"),))
    run = make_run(status="in_progress", updated=at(12, 1))
    assert client.active_jobs(run) == (Job("build", "in_progress"),)
    client.active_jobs(run)
    assert fetched == [1]
    run.updated = at(12, 2)
    client.active_jobs(run)
    assert fetched == [1, 1]


class Headers(dict):
    def get(self, name, default=None):
        return super().get(name, default)


def http_error(code, headers):
    return urllib.error.HTTPError(github.API, code, "error", Headers(headers), None)


@pytest.mark.parametrize(
    ("code", "headers", "expected"),
    [
        (429, {"Retry-After": "30"}, 30),
        (403, {"Retry-After": "12"}, 12),
        (429, {}, 60),
        (403, {}, None),  # a permission error, not a rate limit
        (404, {"Retry-After": "5"}, None),
    ],
)
def test_rate_limit_waits(code, headers, expected):
    assert GitHubClient("token")._rate_wait(code, Headers(headers)) == expected


def test_exhausted_quota_waits_until_reset():
    client = GitHubClient("token")
    client.rate_remaining, client.rate_reset = 0, time.time() + 300
    assert 295 < client._rate_wait(403, Headers()) <= 300


def test_rate_limited_client_sends_nothing_until_the_wait_ends(monkeypatch):
    client = GitHubClient("token")
    sent = []

    def refuse(request, timeout):
        sent.append(request.full_url)
        raise http_error(429, {"Retry-After": "120"})

    monkeypatch.setattr(github, "open_url", refuse)
    with pytest.raises(RateLimited) as error:
        client.runs("o/r")
    assert error.value.wait == 120
    with pytest.raises(RateLimited):
        client.runs("o/r")
    assert len(sent) == 1
    assert client.poll_interval(20) >= 115


def test_poll_interval_stretches_to_keep_quota():
    client = GitHubClient("token")
    assert client.poll_interval(20) == 20
    client.rate_limit, client.rate_remaining, client.rate_reset = 5000, 4000, time.time() + 3600
    client._last_spent = 10
    assert client.poll_interval(20) == 20  # 3500 spare requests last the hour
    client.rate_remaining = 600
    assert 340 < client.poll_interval(20) < 380  # 100 spare requests at 10 per poll
    client.rate_remaining = 400
    assert client.poll_interval(20) > 3600  # only the reserve is left: wait for the reset
    assert client.low_on_quota
