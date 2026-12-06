import pytest

from octopet import auth


@pytest.fixture
def token_file(monkeypatch, tmp_path):
    path = tmp_path / "token"
    monkeypatch.setattr(auth, "_keyring", lambda: None)
    monkeypatch.setattr(auth, "_fallback_file", lambda: path)
    monkeypatch.setattr(auth.time, "time", lambda: 1000)
    return path


def test_legacy_token_still_loads(token_file):
    token_file.write_text("legacy", encoding="utf-8")
    assert auth.load_token() == "legacy"


def test_fallback_replaces_stale_keyring_value(token_file, monkeypatch):
    class Keyring:
        token = "obsolete"
        writable = False

        def get_password(self, service, user):
            return self.token

        def set_password(self, service, user, token):
            if not self.writable:
                raise RuntimeError("Keyring is read-only")
            self.token = token

    keyring = Keyring()
    monkeypatch.setattr(auth, "_keyring", lambda: keyring)
    token_file.write_text("legacy-fallback", encoding="utf-8")
    assert auth.load_token() == "obsolete"
    auth.save_session(auth.Session("new-access", "refresh", 1500, "app"))
    assert auth.load_token() == "new-access"
    keyring.writable = True
    assert auth.save_session(auth.Session("newer-access")) == "system keychain"
    assert auth.load_token() == "newer-access"
    assert not token_file.exists()


def test_device_session_refresh_rotates_both_tokens(token_file, monkeypatch):
    def refresh(url, fields):
        assert url == auth.TOKEN_URL
        assert fields == {
            "client_id": "device-client",
            "grant_type": "refresh_token",
            "refresh_token": "old-refresh",
        }
        return {"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 3600}

    monkeypatch.setattr(auth, "_post", refresh)
    auth.save_session(auth.Session("old-access", "old-refresh", 1020, "device-client"))
    assert auth.load_token() == "new-access"
    assert auth._load_session() == auth.Session("new-access", "new-refresh", 4600, "device-client")
    assert auth.load_token() == "new-access"


def test_temporary_refresh_failure_keeps_saved_session(token_file, monkeypatch):
    def fail(*args):
        raise auth.AuthError("network unavailable")

    monkeypatch.setattr(auth, "_post", fail)
    session = auth.Session("old-access", "old-refresh", 900, "device-client")
    auth.save_session(session)
    with pytest.raises(auth.AuthError, match="network unavailable"):
        auth.load_token()
    assert auth._load_session() == session


def test_sign_out_while_refreshing_does_not_restore_session(token_file, monkeypatch):
    def refresh(*args):
        auth.clear_token()
        return {"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 3600}

    monkeypatch.setattr(auth, "_post", refresh)
    auth.save_session(auth.Session("old-access", "old-refresh", 900, "device-client"))
    assert auth.load_token() == ""
    assert not token_file.exists()
