import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from octopet.github import Run  # noqa: E402


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 1, 1, hour, minute, tzinfo=timezone.utc)


@pytest.fixture(scope="session")
def qt_app():
    # One QApplication for the whole run: widgets need it, not a QGuiApplication.
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_run():
    def make(id=1, repo="o/r", status="completed", conclusion="success", attempt=1,
             created=None, started=None, updated=None, jobs=None):
        created = created or at(12)
        return Run(id=id, repo=repo, workflow="ci", branch="main", event="push", status=status,
                   conclusion=None if status != "completed" else conclusion, url="",
                   started=started or created, updated=updated or started or created, title="",
                   created=created, attempt=attempt, jobs=jobs)
    return make
