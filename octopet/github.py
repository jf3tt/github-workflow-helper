"""Minimal GitHub Actions poller (stdlib only, uses ETags to spare rate limit)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone

from .http import open_url

API = "https://api.github.com"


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


def run_order(run: Run) -> tuple[datetime, int]:
    return run.created or run.started or datetime.min.replace(tzinfo=timezone.utc), run.id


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

    def _get(self, path: str):
        url = API + path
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
            if e.code == 403 and self.rate_remaining == 0:
                raise GitHubError("rate limit exceeded") from e
            if e.code == 404:
                raise GitHubError(f"not found: {path}") from e
            raise GitHubError(f"HTTP {e.code}") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise GitHubError(f"network: {e}") from e

    def _note_rate(self, headers):
        try:
            self.rate_remaining = int(headers.get("X-RateLimit-Remaining"))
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
        out = []
        for r in data.get("workflow_runs", []):
            out.append(
                Run(
                    id=r["id"],
                    repo=repo,
                    workflow=r.get("name") or r.get("path", "workflow"),
                    branch=r.get("head_branch") or "",
                    event=r.get("event", ""),
                    status=r.get("status", ""),
                    conclusion=r.get("conclusion"),
                    url=r.get("html_url", ""),
                    started=_parse_time(r.get("run_started_at") or r.get("created_at")),
                    updated=_parse_time(r.get("updated_at")),
                    title=r.get("display_title") or "",
                    created=_parse_time(r.get("created_at")),
                    attempt=r.get("run_attempt") or 1,
                )
            )
        return out


    def active_jobs(self, run: Run) -> tuple[Job, ...]:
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
