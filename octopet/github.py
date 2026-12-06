"""Minimal GitHub Actions poller (stdlib only, uses ETags to spare rate limit)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from datetime import datetime, timezone

from .http import open_url

API = "https://api.github.com"
# Polls a cached response may go unused before it is dropped.
CACHE_POLLS = 6
# Check less common active statuses every few polls.
SUPPLEMENTAL_EVERY = 3
# Reuse job lists this long while their run reports no change.
JOBS_MAX_AGE = 60.0
# Share of the hourly limit left for the user's other GitHub tools.
RESERVE_SHARE = 0.1


RunKey = tuple[str, int, int]


@dataclass(frozen=True)
class Job:
    name: str
    status: str


@dataclass
class Run:
    id: int
    repo: str
    workflow: str
    branch: str
    event: str
    status: str  # queued | in_progress | completed | waiting | requested | pending
    conclusion: str | None  # success | failure | cancelled | skipped | timed_out | ...
    url: str
    started: datetime | None
    updated: datetime | None
    title: str
    created: datetime | None = None
    attempt: int = 1
    jobs: tuple[Job, ...] | None = None

    @property
    def key(self) -> RunKey:
        return self.repo, self.id, self.attempt

    @property
    def active(self) -> bool:
        return self.status != "completed"

    @property
    def failed(self) -> bool:
        return self.conclusion in ("failure", "timed_out", "startup_failure")


EPOCH = datetime.min.replace(tzinfo=timezone.utc)
# Statuses GitHub reports for runs that have not completed yet.
FAST_STATUSES = ("in_progress", "queued")
ACTIVE_STATUSES = (*FAST_STATUSES, "waiting", "requested", "pending")


def run_order(run: Run) -> tuple[datetime, int]:
    # run_started_at belongs to the latest attempt, so a rerun ranks by when it
    # started while every run is still compared on the same, stable clock.
    return run.started or run.created or EPOCH, run.id


def activity_order(run: Run) -> tuple[datetime, int]:
    """Order runs by their most recent change, such as when they completed."""
    return run.updated or run.started or run.created or EPOCH, run.id


def observation_order(run: Run) -> tuple[int, datetime, bool]:
    return run.attempt, run.updated or run_order(run)[0], not run.active


def active_run(runs, hidden=()) -> Run | None:
    return max(
        (run for run in runs if run.active and run.key not in hidden),
        key=lambda run: (run.status == "in_progress", run_order(run)),
        default=None,
    )


class GitHubError(Exception):
    pass


class AuthRequired(GitHubError):
    """Token missing, expired or revoked."""


class RateLimited(GitHubError):
    """GitHub asked the client to wait before sending more requests."""

    def __init__(self, wait: float):
        super().__init__(f"rate limited, retrying in {max(1, round(wait))} s")
        self.wait = wait


def _parse_time(s: str | None):
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class GitHubClient:
    def __init__(self, token: str = ""):
        self.token = token
        self._etag: dict[str, str] = {}
        self._cache: dict[str, object] = {}
        self.rate_remaining: int | None = None
        self.rate_limit: int | None = None
        self.rate_reset: float | None = None
        self._blocked_until = 0.0
        self._active: dict[str, dict[int, Run]] = {}
        self._polls = 0
        self._used: dict[str, int] = {}
        self._spent = 0
        self._last_spent = 0
        self._jobs: dict[RunKey, tuple[datetime | None, float, tuple[Job, ...]]] = {}

    def _get(self, path: str):
        url = API + path
        wait = self._blocked_until - time.time()
        if wait > 0:
            raise RateLimited(wait)
        self._used[url] = self._polls
        req = urllib.request.Request(url)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        req.add_header("User-Agent", "octopet-desktop-pet")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        if url in self._etag:
            req.add_header("If-None-Match", self._etag[url])
        try:
            with open_url(req, timeout=15) as resp:
                self._note_rate(resp.headers)
                self._spent += 1
                data = json.loads(resp.read().decode("utf-8"))
                if resp.headers.get("ETag"):
                    self._etag[url] = resp.headers["ETag"]
                self._cache[url] = data
                return data
        except urllib.error.HTTPError as e:
            self._note_rate(e.headers)
            if e.code == 304 and url in self._cache:
                return self._cache[url]
            if e.code == 401:
                raise AuthRequired("token expired or revoked") from e
            wait = self._rate_wait(e.code, e.headers)
            if wait is None and e.code == 403 and self._is_secondary_limit(e):
                wait = 60.0
            if wait is not None:
                self._blocked_until = time.time() + wait
                raise RateLimited(wait) from e
            if e.code == 404:
                raise GitHubError(f"not found: {path}") from e
            raise GitHubError(f"HTTP {e.code}") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise GitHubError(f"network: {e}") from e

    def _is_secondary_limit(self, error: urllib.error.HTTPError) -> bool:
        try:
            payload = json.loads(error.read(8192))
        except (OSError, ValueError, TypeError):
            return False
        message = payload.get("message", "") if isinstance(payload, dict) else ""
        return isinstance(message, str) and "secondary rate limit" in message.casefold()

    def _rate_wait(self, code: int, headers) -> float | None:
        """Seconds GitHub asks us to wait, or None if the error is not a rate limit."""
        if code not in (403, 429):
            return None
        retry_after = headers.get("Retry-After") if headers else None
        if retry_after:
            try:
                return max(1.0, float(retry_after))
            except ValueError:
                pass
        if self.rate_remaining == 0:
            return max(1.0, self.rate_reset - time.time()) if self.rate_reset else 60.0
        # A secondary limit without Retry-After: GitHub asks for at least a minute.
        return 60.0 if code == 429 else None

    def finish_poll(self):
        """Close a polling cycle and forget responses that have not been used lately.

        Run and job URLs are unique per run, so without pruning the caches
        would keep one entry for every run seen since the app started.
        """
        self._polls += 1
        stale = {url for url, poll in self._used.items() if self._polls - poll >= CACHE_POLLS}
        for url in stale:
            del self._used[url]
            self._cache.pop(url, None)
            self._etag.pop(url, None)
        expired = time.monotonic() - 4 * JOBS_MAX_AGE
        for key in [key for key, (_, fetched, _) in self._jobs.items() if fetched < expired]:
            del self._jobs[key]
        self._last_spent, self._spent = self._spent, 0

    @property
    def low_on_quota(self) -> bool:
        if self.rate_remaining is None or not self.rate_limit:
            return False
        return self.rate_remaining < self.rate_limit * RESERVE_SHARE * 2

    def poll_interval(self, base: float) -> float:
        """Seconds until the next poll, stretched so the hourly limit lasts until it resets."""
        now = time.time()
        blocked = self._blocked_until - now
        interval = base
        if self.rate_remaining is not None and self.rate_reset and self.rate_limit:
            until_reset = max(0.0, self.rate_reset - now)
            budget = self.rate_remaining - self.rate_limit * RESERVE_SHARE
            if budget <= 0:
                interval = max(base, until_reset + 1)
            elif self._last_spent:
                # Never wait past the reset, when the full limit is available again.
                interval = max(base, min(until_reset * self._last_spent / budget, until_reset + 1))
        return max(interval, blocked)

    def _note_rate(self, headers):
        if not headers:
            return
        for name, attribute in (
            ("X-RateLimit-Remaining", "rate_remaining"),
            ("X-RateLimit-Limit", "rate_limit"),
            ("X-RateLimit-Reset", "rate_reset"),
        ):
            try:
                setattr(self, attribute, int(headers.get(name)))
            except (TypeError, ValueError):
                pass

    def login(self) -> str:
        return self._get("/user").get("login", "")

    def recent_repos(self, limit: int) -> list[str]:
        data = self._get(f"/user/repos?sort=pushed&per_page={limit}")
        return [r["full_name"] for r in data]

    def repositories(self) -> list[str]:
        repos = []
        page = 1
        while True:
            batch = self._get(f"/user/repos?sort=full_name&per_page=100&page={page}")
            repos.extend(repo["full_name"] for repo in batch)
            if len(batch) < 100:
                return repos
            page += 1

    def runs(self, repo: str, per_page: int = 10, *, status: str | None = None) -> list[Run]:
        path = f"/repos/{repo}/actions/runs?per_page={per_page}"
        if status is not None:
            path += f"&status={status}"
        data = self._get(path)
        return [self._parse_run(repo, record) for record in data.get("workflow_runs", [])]

    def _parse_run(self, repo: str, record: dict) -> Run:
        return Run(
            id=record["id"],
            repo=repo,
            workflow=record.get("name") or record.get("path", "workflow"),
            branch=record.get("head_branch") or "",
            event=record.get("event", ""),
            status=record.get("status", ""),
            conclusion=record.get("conclusion"),
            url=record.get("html_url", ""),
            started=_parse_time(record.get("run_started_at") or record.get("created_at")),
            updated=_parse_time(record.get("updated_at")),
            title=record.get("display_title") or "",
            created=_parse_time(record.get("created_at")),
            attempt=record.get("run_attempt") or 1,
        )

    def retain_active_repositories(self, repositories: list[str]):
        for repo in self._active.keys() - set(repositories):
            del self._active[repo]

    def watched_runs(self, repo: str) -> list[Run]:
        recent = self.runs(repo)
        known = {run.id: run for run in recent}
        previously_active = self._active.get(repo, {})
        if self.token and not self.low_on_quota:
            statuses = ACTIVE_STATUSES if self._polls % SUPPLEMENTAL_EVERY == 0 else FAST_STATUSES
            # Reruns retain their original ID and creation time, so the normal
            # recent page may omit a rerun even while other runs are active.
            for status in statuses:
                try:
                    for run in self.runs(repo, per_page=100, status=status):
                        current = known.get(run.id)
                        if current is None or observation_order(run) > observation_order(current):
                            known[run.id] = run
                except (AuthRequired, RateLimited):
                    raise
                except GitHubError:
                    # Preserve the recent page if a supplemental request fails.
                    continue
        if self.token:
            for run_id, previous in previously_active.items():
                current = known.get(run_id)
                if current is not None and observation_order(current) >= observation_order(previous):
                    continue
                path = f"/repos/{repo}/actions/runs/{run_id}"
                try:
                    data = self._get(path)
                    observed = self._parse_run(repo, data)
                    known[run_id] = replace(max(previous, observed, key=observation_order))
                except (AuthRequired, RateLimited):
                    raise
                except GitHubError as error:
                    if str(error).startswith("not found:"):
                        known.pop(run_id, None)
                    else:
                        # The last active snapshot still drives the card and transition tracker.
                        known[run_id] = replace(previous)
        self._active[repo] = {run.id: replace(run) for run in known.values() if run.active} if self.token else {}
        return list(known.values())

    def active_jobs(self, run: Run) -> tuple[Job, ...]:
        cached = self._jobs.get(run.key)
        if cached is not None and cached[0] == run.updated and time.monotonic() - cached[1] < JOBS_MAX_AGE:
            return cached[2]
        jobs = self._fetch_jobs(run)
        self._jobs[run.key] = run.updated, time.monotonic(), jobs
        return jobs

    def _fetch_jobs(self, run: Run) -> tuple[Job, ...]:
        path = f"/repos/{run.repo}/actions/runs/{run.id}/attempts/{run.attempt}/jobs"
        jobs = []
        page = 1
        per_page = 100
        while True:
            data = self._get(f"{path}?per_page={per_page}&page={page}")
            batch = data.get("jobs", [])
            jobs.extend(Job(job["name"], job["status"]) for job in batch
                        if job["status"] != "completed" and job.get("name"))
            if len(batch) < per_page or page * per_page >= data.get("total_count", float("inf")):
                return tuple(jobs)
            page += 1
