"""Discover and verify updates for portable Windows builds."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__

REPO_PATTERN = r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+"
MAX_SIZE = 200 * 1024 * 1024


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    size: int
    digest: str


def release_repository() -> str:
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return ""
    try:
        repo = Path(__file__).with_name("release-repo.txt").read_text(encoding="ascii").strip()
    except OSError:
        return ""
    return repo if re.fullmatch(REPO_PATTERN, repo) else ""


def _version(value: str) -> tuple[int, ...]:
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        return ()
    return tuple(map(int, value.split(".")))


def latest_release(repo: str, current_version: str = __version__) -> Release | None:
    if not re.fullmatch(REPO_PATTERN, repo):
        raise ValueError("Invalid release repository.")
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "Octopet-Updater"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            metadata = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    tag = metadata.get("tag_name", "")
    version = tag.removeprefix("v")
    if metadata.get("draft") or metadata.get("prerelease") or _version(version) <= _version(current_version):
        return None
    url = f"https://github.com/{repo}/releases/download/{tag}/octopet.exe"
    for asset in metadata.get("assets", []):
        if asset.get("name") != "octopet.exe" or asset.get("state") != "uploaded":
            continue
        digest = asset.get("digest") or ""
        size = asset.get("size", 0)
        if (asset.get("browser_download_url") == url and isinstance(size, int)
                and 0 < size <= MAX_SIZE and re.fullmatch(r"sha256:[a-f0-9]{64}", digest)):
            return Release(version, url, size, digest.split(":", 1)[1])
    raise ValueError("The release has no verified Windows executable.")


def download(release: Release, target: Path) -> Path:
    stage = Path(tempfile.mkdtemp(prefix=".octopet-update-", dir=target.parent))
    digest = hashlib.sha256()
    size = 0
    try:
        request = urllib.request.Request(release.url, headers={"User-Agent": "Octopet-Updater"})
        with urllib.request.urlopen(request, timeout=30) as source, (stage / "update.exe").open("xb") as destination:
            while chunk := source.read(128 * 1024):
                size += len(chunk)
                if size > release.size:
                    raise ValueError("Update is larger than expected.")
                digest.update(chunk)
                destination.write(chunk)
        if size != release.size or digest.hexdigest() != release.digest:
            raise ValueError("Update size or SHA-256 does not match the GitHub release.")
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return stage


def install(release: Release, stage: Path, target: Path, log: Path):
    digest = hashlib.sha256()
    with target.open("rb") as current:
        while chunk := current.read(128 * 1024):
            digest.update(chunk)
    log.parent.mkdir(parents=True, exist_ok=True)
    helper = stage / "install-update.ps1"
    shutil.copyfile(Path(__file__).with_name(helper.name), helper)
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    env = dict(os.environ, OCTOPET_UPDATE_TARGET=str(target), OCTOPET_UPDATE_STAGE=str(stage),
               OCTOPET_UPDATE_OLD=digest.hexdigest(), OCTOPET_UPDATE_NEW=release.digest,
               OCTOPET_UPDATE_LOG=str(log), OCTOPET_UPDATE_PID=str(os.getpid()))
    ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        process = subprocess.Popen(
            [str(powershell), "-NoProfile", "-NonInteractive", "-File", str(helper)],
            env=env, cwd=powershell.parent, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    finally:
        ctypes.windll.kernel32.SetDllDirectoryW(str(sys._MEIPASS))

    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if (stage / "ready").is_file() and process.poll() is None:
            return
        if process.poll() is not None:
            break
        time.sleep(0.1)
    if process.poll() is None:
        process.terminate()
        process.wait(timeout=5)
    raise OSError("Windows could not start the Octopet update helper.")
