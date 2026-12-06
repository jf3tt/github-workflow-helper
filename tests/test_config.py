import pytest

from octopet import config


def test_failed_config_replace_preserves_settings(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    monkeypatch.setattr(config, "config_path", lambda: path)
    original = config.Config(repos=["owner/repo"], poll_seconds=45)
    original.save()

    def fail(*args):
        raise OSError("File is locked")

    monkeypatch.setattr(config.os, "replace", fail)
    with pytest.raises(OSError, match="File is locked"):
        config.Config().save()
    assert config.Config.load() == original
    assert list(tmp_path.iterdir()) == [path]
