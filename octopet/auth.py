"""GitHub sign-in through the browser (OAuth 2.0 Device Authorization Flow).

The user is sent to github.com/login/device, types a short code and sees
GitHub's consent page listing the permissions Octopet asks for. No client
secret is needed, so the client id can ship inside the binary.

Works with both an OAuth App (permissions = `scope`) and a GitHub App
(permissions come from the app settings; `scope` is ignored).
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from threading import Lock

from .config import config_path, write_text_atomically
from .http import open_url

try:
    from ._client_id import CLIENT_ID as BUILTIN_CLIENT_ID
except ImportError:  # pragma: no cover
    BUILTIN_CLIENT_ID = ""

DEVICE_CODE_URL = "https://github.com/login/device/code"
TOKEN_URL = "https://github.com/login/oauth/access_token"
KEYRING_SERVICE = "octopet"
KEYRING_USER = "github-token"
FALLBACK_PREFIX = "octopet:"


class AuthError(Exception):
    pass


class SignInRequired(AuthError):
    pass


@dataclass(frozen=True)
class Session:
    access_token: str
    refresh_token: str = ""
    expires_at: float = 0
    client_id: str = ""

    @classmethod
    def from_response(cls, data: dict, cid: str) -> Session:
        expires_in = int(data.get("expires_in") or 0)
        return cls(
            data["access_token"],
            data.get("refresh_token") or "",
            time.time() + expires_in if expires_in else 0,
            cid,
        )


@dataclass
class DeviceCode:
    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int


def client_id(cfg_value: str = "") -> str:
    return os.environ.get("OCTOPET_CLIENT_ID") or cfg_value or BUILTIN_CLIENT_ID


def _post(url: str, fields: dict) -> dict:
    body = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", "octopet-desktop-pet")
    try:
        with open_url(req, timeout=20) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except ValueError:
            raise AuthError(f"HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise AuthError(f"network: {e}") from e


def request_device_code(cid: str, scope: str) -> DeviceCode:
    if not cid:
        raise AuthError("no OAuth client id configured (see README → Sign-in)")
    data = _post(DEVICE_CODE_URL, {"client_id": cid, "scope": scope})
    if "error" in data:
        if data["error"] == "device_flow_disabled":
            raise AuthError("Device Flow is disabled in the GitHub app settings")
        if data["error"] == "Not Found":
            raise AuthError(f"GitHub does not know OAuth client id {cid!r}")
        raise AuthError(data.get("error_description") or data["error"])
    return DeviceCode(
        device_code=data["device_code"],
        user_code=data["user_code"],
        verification_uri=data.get("verification_uri", "https://github.com/login/device"),
        expires_in=int(data.get("expires_in", 900)),
        interval=int(data.get("interval", 5)),
    )


def poll_for_token(cid: str, code: DeviceCode, cancelled=lambda: False) -> Session:
    """Block until the user approves (returns token) or it fails (raises)."""
    interval = code.interval
    deadline = time.monotonic() + code.expires_in
    while time.monotonic() < deadline:
        for _ in range(interval * 10):
            if cancelled():
                raise AuthError("cancelled")
            time.sleep(0.1)
        data = _post(
            TOKEN_URL,
            {
                "client_id": cid,
                "device_code": code.device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
        )
        if data.get("access_token"):
            return Session.from_response(data, cid)
        err = data.get("error")
        if err == "authorization_pending":
            continue
        if err == "slow_down":
            interval = int(data.get("interval", interval + 5))
            continue
        if err == "access_denied":
            raise AuthError("access denied on GitHub")
        if err == "expired_token":
            raise AuthError("code expired, try again")
        raise AuthError(data.get("error_description") or err or "unknown error")
    raise AuthError("code expired, try again")


# --------------------------------------------------------------------------- storage
# Token lives in the OS credential store (Windows Credential Manager, macOS
# Keychain, Secret Service on Linux). Falls back to a file next to the config
# when no keyring backend is usable (e.g. headless Linux).

def _keyring():
    try:
        import keyring
        from keyring.backends import fail

        if isinstance(keyring.get_keyring(), fail.Keyring):
            return None
        return keyring
    except Exception:
        return None


def _fallback_file():
    return config_path().with_name("token")


def _load_secret() -> str:
    # A failed keyring write can leave an older token in the keyring.
    try:
        fallback = _fallback_file().read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        fallback = ""
    if fallback.startswith(FALLBACK_PREFIX):
        return fallback.removeprefix(FALLBACK_PREFIX)
    kr = _keyring()
    if kr:
        try:
            tok = kr.get_password(KEYRING_SERVICE, KEYRING_USER)
            if tok:
                return tok
        except Exception:
            pass
    return fallback


def _save_secret(token: str) -> str:
    """Returns where it was stored (for the UI)."""
    fallback = _fallback_file()
    kr = _keyring()
    if kr:
        try:
            kr.set_password(KEYRING_SERVICE, KEYRING_USER, token)
        except Exception:
            pass
        else:
            try:
                fallback.unlink(missing_ok=True)
            except OSError:
                # Keep the preferred copy current if removal is unavailable.
                write_text_atomically(fallback, FALLBACK_PREFIX + token)
                return str(fallback)
            return "system keychain"
    write_text_atomically(fallback, FALLBACK_PREFIX + token)
    return str(fallback)


def _clear_secret() -> None:
    kr = _keyring()
    if kr:
        try:
            kr.delete_password(KEYRING_SERVICE, KEYRING_USER)
        except Exception:
            pass
    f = _fallback_file()
    if f.exists():
        f.unlink()


# Serialize credential updates inside the process. Compare again after the
# network call so a concurrent sign-out or sign-in wins over a pending refresh.
_session_lock = Lock()


def _load_session() -> Session:
    secret = _load_secret()
    if not secret.startswith("{"):
        return Session(secret)
    try:
        return Session(**json.loads(secret))
    except (TypeError, ValueError):
        raise SignInRequired("Saved GitHub session is unreadable. Sign in again.") from None


def save_session(session: Session) -> str:
    with _session_lock:
        return _save_secret(json.dumps(asdict(session)) if session.refresh_token else session.access_token)


def load_token() -> str:
    with _session_lock:
        session = _load_session()
    if not session.refresh_token or time.time() < session.expires_at - 60:
        return session.access_token
    data = _post(TOKEN_URL, {
        "client_id": session.client_id,
        "grant_type": "refresh_token",
        "refresh_token": session.refresh_token,
    })
    with _session_lock:
        current = _load_session()
        if current != session:
            return current.access_token
        if data.get("error") in ("bad_refresh_token", "invalid_grant"):
            # Keep the access token for legacy readers, but stop retrying the
            # rejected refresh token. The API will reject it once it expires.
            _save_secret(session.access_token)
            if time.time() < session.expires_at:
                return session.access_token
            raise SignInRequired("GitHub session expired. Sign in again.")
        if not data.get("access_token") or not data.get("refresh_token"):
            raise AuthError("GitHub could not refresh the session. Retrying automatically.")
        renewed = Session.from_response(data, session.client_id)
        _save_secret(json.dumps(asdict(renewed)))
        return renewed.access_token


def clear_token() -> None:
    with _session_lock:
        _clear_secret()
