from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path


def config_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "octopet" / "config.json"


def write_text_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}-", delete=False
    )
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass
class Config:
    # None keeps the legacy behavior: an empty list selects recent repositories.
    repos: list[str] = field(default_factory=list)
    auto_repos: int = 5
    watch_recent: bool | None = None
    # OAuth app used for browser sign-in. Empty = the id baked in at build time.
    client_id: str = ""
    # OAuth App scope shown on GitHub's consent page. "repo" is needed to read
    # Actions of private repos; use "" if you only watch public repos.
    scope: str = "repo"
    poll_seconds: int = 20
    pet_size: int = 80
    notify: bool = True
    auto_update: bool = True
    show_pet: bool = True
    animate_pet: bool = True
    x: int | None = None
    y: int | None = None

    @property
    def use_recent_repos(self) -> bool:
        return not self.repos if self.watch_recent is None else self.watch_recent

    @classmethod
    def load(cls) -> "Config":
        path = config_path()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
                return cls(**known)
            except (OSError, ValueError, TypeError):
                pass
        return cls()

    def save(self) -> None:
        write_text_atomically(config_path(), json.dumps(asdict(self), indent=2))


def resolve_token(cfg: Config) -> str:
    """Env override (for advanced use) first, then the token from browser sign-in."""
    for var in ("OCTOPET_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(var):
            return os.environ[var].strip()
    from .auth import load_token

    return load_token()
