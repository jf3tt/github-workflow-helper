from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from pathlib import Path
import html
import re
import shutil
import sys
import threading
import time
import webbrowser

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import __version__, auth, ui, updater
from .animation import CELEBRATION_SECONDS, EFFECT_MOODS, IDLE_AFTER_SECONDS, REACTION_SECONDS, paint_effect, pose
from .art import DESKTOP_FACE_X, REFERENCE_SIZE, ArtStore
from .config import Config, config_path, resolve_token
from .github import AuthRequired, GitHubClient, GitHubError, Run, RunKey, active_run, activity_order, run_order


PET_SIZES = {
    56: "Small",
    80: "Medium",
    112: "Large",
    144: "Extra large",
}


def selection(cfg: Config) -> tuple[bool, tuple[str, ...]]:
    return cfg.use_recent_repos, tuple(cfg.repos)


class Poller(QObject):
    updated = Signal(object, object, str, dict, str, bool)
    repositories_loaded = Signal(list, str)

    def __init__(self, cfg: Config):
        super().__init__()
        self.cfg = cfg
        self._wake = threading.Event()
        self._load_repos = threading.Event()
        self._stop = False
        self._client = GitHubClient()
        self._login = ""
        self.hidden_runs: frozenset[RunKey] = frozenset()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self._thread.start()

    def refresh(self):
        self._wake.set()

    def load_repositories(self):
        self._load_repos.set()
        self.refresh()

    def stop(self):
        self._stop = True
        self.refresh()

    def _loop(self):
        while not self._stop:
            self._wake.clear()
            current_selection = selection(self.cfg)
            recent, configured = current_selection
            load_repos = self._load_repos.is_set()
            if load_repos:
                self._load_repos.clear()
            watched = None if recent else list(configured)
            batches = {}
            error = ""
            try:
                token = resolve_token(self.cfg)
                if token != self._client.token:
                    self._client = GitHubClient(token)
                    self._login = ""
                if token and not self._login:
                    self._login = self._client.login()
                if load_repos:
                    self._fetch_repositories()
                    load_repos = False
                if recent:
                    watched = self._client.recent_repos(self.cfg.auto_repos) if token else []
                if watched is not None:
                    self._client.retain_active_repositories(watched)
                for repo in watched or []:
                    try:
                        batches[repo] = self._client.watched_runs(repo)
                    except AuthRequired:
                        raise
                    except GitHubError as e:
                        error = str(e)
                if self.cfg.notify or self.cfg.animate_pet:
                    # Cards need jobs for the runs they show; the pet needs them
                    # for every active run to tell which ones await approval.
                    for batch in batches.values():
                        for run in batch:
                            if not run.active or (not self.cfg.animate_pet and run.key in self.hidden_runs):
                                continue
                            try:
                                run.jobs = self._client.active_jobs(run)
                            except AuthRequired:
                                raise
                            except GitHubError:
                                # Keep reporting this run when its job details are unavailable.
                                pass
            except AuthRequired as e:
                self._login, error = "", str(e)
            except GitHubError as e:
                error = str(e)
            except Exception as e:
                error = f"{type(e).__name__}: {e}"
            self._client.finish_poll()
            if load_repos:
                self.repositories_loaded.emit([], error)
            self.updated.emit(current_selection, watched, self._login, batches, error, bool(self._login))
            interval = max(self.cfg.poll_seconds, 120) if not self._client.token else self.cfg.poll_seconds
            self._wake.wait(interval)

    def _fetch_repositories(self):
        if not self._login:
            self.repositories_loaded.emit([], "Sign in to list your repositories.")
            return
        try:
            self.repositories_loaded.emit(self._client.repositories(), "")
        except GitHubError as e:
            self.repositories_loaded.emit([], str(e))


class _LoginWorker(QObject):
    code_ready = Signal(str, str)  # user_code, verification_uri
    done = Signal(str)  # token
    failed = Signal(str)


class LoginDialog(QDialog):
    """Shows the device code and waits while the user approves on github.com."""

    signed_in = Signal()

    def __init__(self, cfg: Config):
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        self.cfg = cfg
        self.setWindowTitle("Sign in to GitHub — Octopet")
        self.setMinimumWidth(380)
        self.setStyleSheet(ui.window_style())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)
        lay.addWidget(ui.heading("Connect to GitHub"))
        self.info = QLabel("Requesting a sign-in code from GitHub…")
        self.info.setWordWrap(True)
        self.code = QLabel("")
        self.code.setAlignment(Qt.AlignCenter)
        self.code.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.code.setStyleSheet("font-family:Consolas,Menlo,monospace;font-size:29px;font-weight:bold;padding:9px")
        self.code.hide()
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setObjectName("secondaryText")
        buttons = QHBoxLayout()
        self.open_btn = QPushButton("Copy code && open GitHub")
        self.open_btn.setObjectName("primaryButton")
        self.open_btn.clicked.connect(self._open)
        self.open_btn.setEnabled(False)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.open_btn)
        for w in (self.info, self.code, self.status):
            lay.addWidget(w)
        lay.addLayout(buttons)

        self._uri = ""
        self._cancel = False
        self._worker = _LoginWorker()
        self._worker.code_ready.connect(self._on_code)
        self._worker.done.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        cid = auth.client_id(self.cfg.client_id)
        try:
            dc = auth.request_device_code(cid, self.cfg.scope)
            self._worker.code_ready.emit(dc.user_code, dc.verification_uri)
            token = auth.poll_for_token(cid, dc, cancelled=lambda: self._cancel)
            self._worker.done.emit(token)
        except auth.AuthError as e:
            if not self._cancel:
                self._worker.failed.emit(str(e))

    def _on_code(self, user_code: str, uri: str):
        self._uri = uri
        self.code.setText(user_code)
        self.code.show()
        self.info.setText(
            "GitHub will ask you to enter this code and then show which permissions "
            "Octopet requests. Approve them to finish signing in."
        )
        self.status.setText("Waiting for approval in your browser…")
        self.open_btn.setEnabled(True)
        self._open()
        self.adjustSize()

    def _open(self):
        QGuiApplication.clipboard().setText(self.code.text())
        webbrowser.open(self._uri)
        self.status.setText(f"Code copied. Waiting for approval at {self._uri} …")

    def _on_done(self, token: str):
        where = auth.save_token(token)
        self.status.setText(f"Signed in. Token saved to {where}.")
        self.signed_in.emit()
        QTimer.singleShot(600, self.accept)

    def _on_failed(self, msg: str):
        self.code.hide()
        self.open_btn.setEnabled(False)
        hint = ""
        if "client id" in msg:
            hint = (
                "<br><br>Register an OAuth App on GitHub (Settings → Developer settings → OAuth Apps), "
                "tick <b>Enable Device Flow</b>, and put its Client ID into <code>client_id</code> "
                "in config.json or build with <code>-ClientId</code>."
            )
        self.info.setText(f"<span style='color:#f85149'>Sign-in failed: {html.escape(msg)}</span>{hint}")
        self.status.setText("")
        self.adjustSize()

    def done(self, r):  # noqa: A003 - QDialog API
        self._cancel = True
        super().done(r)


class RepositoryDialog(QDialog):
    def __init__(self, cfg: Config, watched: list[str]):
        super().__init__(None, Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Octopet — Watched repositories")
        self.setStyleSheet(ui.window_style())
        self.resize(480, 510)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(ui.heading("Watched repositories"))
        self.recent = ui.CheckBox(f"Automatically watch the {cfg.auto_repos} most recently pushed repositories")
        self.recent.setChecked(cfg.use_recent_repos)
        layout.addWidget(self.recent)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search repositories")
        self.search.setAccessibleName("Search repositories")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.repos = QListWidget()
        self.repos.setAccessibleName("Available repositories")
        layout.addWidget(self.repos)
        self.message = QLabel("Loading repositories…")
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        self.message.setObjectName("secondaryText")
        layout.addWidget(self.message)
        row = QHBoxLayout()
        self.manual = QLineEdit()
        self.manual.setPlaceholderText("owner/repository")
        self.manual.setAccessibleName("Repository to add")
        self.manual.returnPressed.connect(self._add_manual)
        row.addWidget(self.manual)
        self.add = QPushButton("Add")
        self.add.clicked.connect(self._add_manual)
        row.addWidget(self.add)
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setObjectName("primaryButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.items: dict[str, QListWidgetItem] = {}
        checked = cfg.repos or (watched if cfg.use_recent_repos else [])
        for repo in checked:
            self._add_repo(repo, True)
        self.recent.toggled.connect(self._update_enabled)
        self._update_enabled(cfg.use_recent_repos)

    def _update_enabled(self, recent: bool):
        for widget in (self.search, self.repos, self.manual, self.add):
            widget.setEnabled(not recent)

    def _filter(self, query: str):
        for key, item in self.items.items():
            item.setHidden(query.strip().casefold() not in key)

    def _add_repo(self, repo: str, checked: bool):
        key = repo.casefold()
        if key not in self.items:
            self.items[key] = QListWidgetItem(repo, self.repos)
            self.items[key].setCheckState(Qt.Unchecked)
        if checked:
            self.items[key].setCheckState(Qt.Checked)

    def _add_manual(self):
        repo = self.manual.text().strip()
        if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo) or repo.split("/")[-1] in (".", ".."):
            self.message.setText("Enter a repository as owner/repository.")
            return
        self._add_repo(repo, True)
        self.manual.clear()
        self.message.clear()
        self._filter(self.search.text())

    def set_repositories(self, repos: list[str], error: str):
        for repo in repos:
            self._add_repo(repo, False)
        self.repos.sortItems()
        self._filter(self.search.text())
        self.message.setText(error)

    def checked_repositories(self) -> list[str]:
        return [item.text() for item in self.items.values() if item.checkState() == Qt.Checked]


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


class DesktopPet(QLabel):
    """An animated desktop sprite with access to the tray menu."""

    def __init__(self, art: ArtStore, cfg: Config, menu: QMenu):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Octopet")
        self.setAccessibleName("Octopet desktop pet")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setFixedSize(cfg.pet_size, cfg.pet_size)
        self._art, self._cfg, self._menu = art, cfg, menu
        self._mood = "idle"
        self._started = time.monotonic()
        self._reaction = ""
        self._reacted_at = self._started
        self._press: QPoint | None = None
        self._origin = QPoint()
        self._dragging = False
        self._displayed: tuple[str, int] | None = None
        self._frames: dict[tuple[str, int], QPixmap] = {}
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._restore_position()

    def _restore_position(self):
        if self._cfg.x is not None and self._cfg.y is not None:
            pos = QPoint(self._cfg.x, self._cfg.y)
            if any(screen.availableGeometry().contains(QRect(pos, self.size()))
                   for screen in QGuiApplication.screens()):
                self.move(pos)
                return
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 10, screen.bottom() - self.height() - 86)

    def _remember_position(self, position: QPoint, screen):
        area = screen.availableGeometry()
        self.move(max(area.left(), min(position.x(), area.right() - self.width() + 1)),
                  max(area.top(), min(position.y(), area.bottom() - self.height() + 1)))
        self._cfg.x, self._cfg.y = self.x(), self.y()

    def anchor_geometry(self) -> QRect:
        rect = self.frameGeometry()
        shift = DESKTOP_FACE_X / REFERENCE_SIZE - 0.5
        rect.translate(round(self.width() * shift), 0)
        return rect

    def refresh_appearance(self):
        size = self._cfg.pet_size
        if size != self.width():
            old_screen = self.screen()
            offset = (self.width() - size) // 2
            self.setFixedSize(size, size)
            self._remember_position(self.pos() + QPoint(offset, offset), old_screen)
        self._frames.clear()
        self._displayed = None
        self._render_frame()

    def set_mood(self, mood: str):
        if mood != self._mood:
            self._mood = mood
            self._reaction = ""
            self._started = time.monotonic()
            self._render_frame()

    def react(self, reaction: str):
        if self._cfg.animate_pet:
            self._reaction = reaction
            self._reacted_at = time.monotonic()
            self._render_frame()

    def enterEvent(self, event):
        settled = self._mood in ("success", "failure") and time.monotonic() - self._started >= IDLE_AFTER_SECONDS
        if (self._mood == "idle" or settled) and not self._dragging:
            self.react("wave")
        super().enterEvent(event)

    def set_animation(self, enabled: bool):
        self._reaction = ""
        self._started = time.monotonic()
        self._timer.stop()
        if enabled and self.isVisible():
            self._timer.start()
        self._render_frame()
        self.update()

    def _tick(self):
        self._render_frame()
        effect = self._effect()
        if effect in EFFECT_MOODS and (
            effect != "success" or time.monotonic() - self._started < CELEBRATION_SECONDS + 0.15
        ):
            self.update()

    def _effect(self) -> str:
        if self._reaction:
            return "chord" if self._reaction == "finale" and time.monotonic() - self._reacted_at < 0.85 else ""
        if self._mood in ("failure", "success") and time.monotonic() - self._started >= IDLE_AFTER_SECONDS:
            return ""
        return self._mood

    def _render_frame(self):
        now = time.monotonic()
        if self._reaction and now - self._reacted_at >= REACTION_SECONDS[self._reaction]:
            if self._reaction == "finale" and self._mood == "success":
                # Celebrate once the bow ends instead of during it.
                self._started = now
            self._reaction = ""
        elapsed = now - (self._reacted_at if self._reaction else self._started)
        key = pose(self._mood, elapsed, self._reaction) if self._cfg.animate_pet else (self._mood, 0)
        if key == self._displayed:
            return
        if key not in self._frames:
            image = self._art.desktop_frame(*key, self.width())
            if image is None:
                return
            self._frames[key] = QPixmap.fromImage(image)
        self.setPixmap(self._frames[key])
        self._displayed = key

    def showEvent(self, event):
        super().showEvent(event)
        self._render_frame()
        if self._cfg.animate_pet:
            self._timer.start()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._cfg.animate_pet:
            painter = QPainter(self)
            start = self._reacted_at if self._reaction else self._started
            paint_effect(painter, self._effect(), time.monotonic() - start, self.width())
            painter.end()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._origin = self.pos()
            self._dragging = False

    def mouseMoveEvent(self, event):
        if self._press is None or not event.buttons() & Qt.LeftButton:
            return
        delta = event.globalPosition().toPoint() - self._press
        if self._dragging or delta.manhattanLength() >= QApplication.startDragDistance():
            self._dragging = True
            self.move(self._origin + delta)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self._press is None:
            return
        self._press = None
        if self._dragging:
            self._dragging = False
            screen = QGuiApplication.screenAt(event.globalPosition().toPoint()) or self.screen()
            self._remember_position(self.pos(), screen)
            self._cfg.save()
        else:
            self._menu.popup(event.globalPosition().toPoint())

    def contextMenuEvent(self, event):
        self._menu.popup(event.globalPos())


class StatusToast(QWidget):
    dismissed = Signal()

    WIDTH = 284
    LIVE_HEIGHT = 94

    def __init__(self, art: ArtStore, cfg: Config, parent: QWidget | None = None):
        self._live = parent is not None
        flags = Qt.Widget if self._live else Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        super().__init__(parent, flags)
        if not self._live:
            self.setAttribute(Qt.WA_ShowWithoutActivating)
            self.setAttribute(Qt.WA_TranslucentBackground)
            if sys.platform == "darwin":
                self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
            self.setWindowTitle("Octopet")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedSize(self.WIDTH, self.LIVE_HEIGHT if self._live else 70)
        self._dark = ui.dark_mode()
        self._apply_theme()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._card = QFrame()
        self._card.setObjectName("toastCard")
        outer.addWidget(self._card)
        layout = QHBoxLayout(self._card)
        layout.setContentsMargins(10, 7, 8, 7)
        layout.setSpacing(8)
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignCenter)
        self.icon.setFixedSize(36, 36)
        layout.addWidget(self.icon)
        labels = QVBoxLayout()
        labels.setSpacing(3)
        labels.setAlignment(Qt.AlignVCenter)
        self.name = ui.heading("", "toastTitle")
        self.name.setWordWrap(False)
        self.status = ui.heading("", "toastStatus")
        self.status.setWordWrap(False)
        labels.addWidget(self.name)
        labels.addWidget(self.status)
        self.job = ui.heading("", "jobName")
        self.job.setWordWrap(False)
        self.job.setVisible(self._live)
        labels.addWidget(self.job)
        layout.addLayout(labels, 1)
        close = QToolButton()
        close.setText("×")
        close.setAccessibleName("Dismiss notification")
        close.setToolTip("Dismiss notification")
        close.setFixedSize(28, 30)
        close.clicked.connect(self.dismiss)
        layout.addWidget(close)
        self._art = art
        self._cfg = cfg
        self._mood = "idle"
        self._url = ""
        self._pet: DesktopPet | None = None
        self._lower_card: QWidget | None = None
        self._remaining = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        self._reposition = QTimer(self)
        self._reposition.setSingleShot(True)
        self._reposition.timeout.connect(self._place)

    def _apply_theme(self):
        _, card_color, text, _, edge, accent, selection_color = ui.colors()
        self.setStyleSheet(f"""
            QFrame#toastCard {{ background: {card_color}; border: 1px solid {edge}; border-radius: 12px; }}
            QFrame#toastCard[keyboardFocus="true"] {{ border: 2px solid {accent}; }}
            QLabel {{ color: {text}; background: transparent; }}
            QLabel#toastTitle {{ font-weight: bold; font-size: 13px; }}
            QToolButton {{ color: {text}; background: transparent; border: 1px solid transparent;
                           border-radius: 6px; font-size: 19px; min-height: 0; padding: 0; }}
            QToolButton:hover {{ background: {selection_color}; }}
            QToolButton:focus {{ border: 2px solid {accent}; }}
        """)

    def set_anchor(self, pet: DesktopPet, lower_card: QWidget | None = None):
        self._pet = pet
        pet.installEventFilter(self)
        if lower_card is not None:
            self._lower_card = lower_card
            lower_card.installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched in (self._pet, self._lower_card) and self.isVisible() and event.type() in (
            QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide
        ):
            self._reposition.start(0)
        return super().eventFilter(watched, event)

    def _place(self):
        pet = self._pet if self._pet is not None and self._pet.isVisible() else None
        lower = self._lower_card if self._lower_card is not None and self._lower_card.isVisible() else None
        anchor = pet or lower
        if anchor is None:
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            self.move(ui.toast_position(screen.availableGeometry(), self.size()))
            return
        rect = pet.anchor_geometry() if pet is not None else anchor.frameGeometry()
        if lower is not None and lower is not anchor:
            rect = rect.united(lower.frameGeometry())
        screen = QGuiApplication.screenAt(anchor.frameGeometry().center()) or anchor.screen()
        self.move(ui.toast_position(screen.availableGeometry(), self.size(), rect))

    def present(self, run: Run, old_status: str | None = None):
        if self._dark != ui.dark_mode():
            self._dark = ui.dark_mode()
            self._apply_theme()

        def readable(status: str) -> str:
            return status.replace("_", " ").capitalize()

        current = readable(run.conclusion or run.status)
        transition = f"{readable(old_status)} → {current}" if old_status else current
        name = f"{run.repo.split('/')[-1]} · {run.workflow}"
        title = run.repo if self._live else name
        self.name.setText(self.name.fontMetrics().elidedText(title, Qt.ElideRight, 180))
        self.name.setToolTip(f"{run.repo} · {run.workflow}")
        summary = f"{transition} · {run.workflow}" if self._live else transition
        if run.failed or run.conclusion == "action_required":
            mood, color = "failure", "#ff7b72"
        elif run.conclusion == "success":
            mood, color = "success", "#56d364"
        elif run.active:
            mood, color = "running", "#e3b341"
        else:
            mood, color = "idle", "#b1bac4"
        if not ui.dark_mode():
            color = {"failure": "#a22433", "success": "#246539", "running": "#815100", "idle": "#4b5a70"}[mood]
        self.status.setStyleSheet(f"color:{color}; font-weight:600")
        self.status.setText(self.status.fontMetrics().elidedText(summary, Qt.ElideRight, 180))
        self.status.setToolTip(summary)
        details = ""
        if self._live:
            if run.jobs is None:
                details = "Job details unavailable"
            else:
                running = [job.name for job in run.jobs if job.status == "in_progress"]
                names = running or [job.name for job in run.jobs]
                if names:
                    details = ("Job: " if running else "Waiting: ") + names[0]
                    if len(names) > 1:
                        details += f" +{len(names) - 1}"
                else:
                    details = "Waiting for a job"
                self.job.setToolTip("\n".join(names))
            self.job.setText(self.job.fontMetrics().elidedText(details, Qt.ElideRight, 180))
            if run.jobs is None:
                self.job.setToolTip("")
        self.setAccessibleName(f"{name}: {transition}. {details}".rstrip())
        self.setAccessibleDescription("Open the workflow run on GitHub.")
        self._mood = mood
        self.refresh_icon()
        self._url = run.url
        self.setCursor(Qt.PointingHandCursor if self._url else Qt.ArrowCursor)
        if self._live:
            self.show()
        else:
            self._place()
            self._remaining = 5500
            self._timer.start(self._remaining)
            if not self.isVisible():
                self.show()
                self.raise_()
            if self.underMouse():
                self._pause()

    def _pause(self):
        if self._timer.isActive():
            self._remaining = max(900, self._timer.remainingTime())
            self._timer.stop()

    def enterEvent(self, event):
        self._pause()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.isVisible() and self._remaining:
            self._timer.start(self._remaining)
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self._card.setProperty("keyboardFocus", True)
        self._card.style().unpolish(self._card)
        self._card.style().polish(self._card)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self._card.setProperty("keyboardFocus", False)
        self._card.style().unpolish(self._card)
        self._card.style().polish(self._card)
        super().focusOutEvent(event)

    def refresh_icon(self):
        art = self._art.scaled("glance" if self._mood == "running" else self._mood, 0, 36)
        if art is not None:
            self.icon.setPixmap(QPixmap.fromImage(art))

    def hide_card(self):
        self._remaining = 0
        self._timer.stop()
        self._reposition.stop()
        self.hide()

    def dismiss(self):
        self.hide_card()
        self.dismissed.emit()

    def _open(self):
        if self._url:
            webbrowser.open(self._url)
            if not self._live:
                self.dismiss()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._open()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._open()
        elif event.key() == Qt.Key_Escape:
            self.dismiss()
        else:
            super().keyPressEvent(event)


class ActiveCards(QWidget):
    """Stack one current workflow card per repository, with overflow scrolling."""

    dismissed = Signal(object)
    GAP = 8

    def __init__(self, pet: DesktopPet, art: ArtStore, cfg: Config):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Active workflows")
        self.setAccessibleName("Active workflows")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self._pet, self._art, self._cfg = pet, art, cfg
        self._cards: dict[RunKey, StatusToast] = {}
        self._runs: dict[RunKey, Run] = {}
        self._placement = QTimer(self)
        self._placement.setSingleShot(True)
        self._placement.timeout.connect(self._place)
        pet.installEventFilter(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._scroll = QScrollArea()
        self._scroll.setObjectName("settingsScroll")
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self._scroll)
        self._body = QWidget()
        self._body.setObjectName("settingsBody")
        self._scroll.setWidget(self._body)
        self._items = QVBoxLayout(self._body)
        self._items.setContentsMargins(0, 0, 0, 0)
        self._items.setSpacing(self.GAP)
        self._items.setAlignment(Qt.AlignTop)
        self.setStyleSheet(ui.window_style())

    def update_runs(self, runs: list[Run]):
        by_key = {run.key: run for run in runs}
        for key in tuple(self._cards):
            if key not in by_key:
                card = self._cards.pop(key)
                self._items.removeWidget(card)
                card.hide()
                card.deleteLater()
        for index, run in enumerate(runs):
            card = self._cards.get(run.key)
            if card is None:
                card = self._cards[run.key] = StatusToast(self._art, self._cfg, self._body)
                card.dismissed.connect(lambda key=run.key: self.dismissed.emit(key))
            if self._items.indexOf(card) != index:
                self._items.insertWidget(index, card)
            if self._runs.get(run.key) != run:
                card.present(run)
        self._runs = by_key
        if runs:
            self._body.setMinimumHeight(len(runs) * (StatusToast.LIVE_HEIGHT + self.GAP) - self.GAP)
            self._place()
            if not self.isVisible():
                self.show()
                self.raise_()
        else:
            self._placement.stop()
            self.hide()

    def eventFilter(self, watched, event):
        if watched is self._pet and self.isVisible() and event.type() in (
            QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide
        ):
            self._placement.start(0)
        return super().eventFilter(watched, event)

    def _place(self):
        if not self._cards:
            return
        rect = self._pet.anchor_geometry() if self._pet.isVisible() else None
        screen = QGuiApplication.screenAt(rect.center() if rect is not None else QCursor.pos())
        area = (screen or self._pet.screen()).availableGeometry()
        full_height = self._body.minimumHeight()
        if rect is None:
            budget = max(1, area.height() - 24)
        else:
            above = rect.top() - area.top() - self.GAP
            below = area.bottom() - rect.bottom() - self.GAP
            budget = above if above >= StatusToast.LIVE_HEIGHT else max(above, below)
        height = min(full_height, max(StatusToast.LIVE_HEIGHT, budget), area.height())
        bar = self._scroll.verticalScrollBar().sizeHint().width() if height < full_height else 0
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn if bar else Qt.ScrollBarAlwaysOff)
        self.resize(StatusToast.WIDTH + bar, height)
        self.move(ui.toast_position(area, self.size(), rect))


class SettingsDialog(QDialog):
    def __init__(self, app: Octopet):
        super().__init__(None, Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint
                         | Qt.WindowMinimizeButtonHint | Qt.WindowCloseButtonHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Octopet Settings")
        self.setStyleSheet(ui.window_style())
        self.setMinimumSize(370, 300)
        self.resize(460, 656)
        self._app = app
        cfg = app.cfg
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(10)

        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(scroll, 1)
        body = QWidget()
        body.setObjectName("settingsBody")
        scroll.setWidget(body)
        contents = QVBoxLayout(body)
        contents.setContentsMargins(2, 0, 4, 0)
        contents.setSpacing(10)

        header = QHBoxLayout()
        title = QVBoxLayout()
        title.setSpacing(4)
        title.addWidget(ui.heading("Settings"))
        title.addWidget(ui.heading("Changes are saved automatically.", "secondaryText"))
        header.addLayout(title, 1)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(62, 62)
        self.preview.setAccessibleName("Octocat preview")
        header.addWidget(self.preview)
        self.refresh_preview()
        contents.addLayout(header)

        appearance = ui.section("Appearance", contents)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(8)
        appearance.addLayout(form)
        size = ui.Dropdown()
        for pixels, label in PET_SIZES.items():
            size.addItem(f"{label} ({pixels} px)", pixels)
        size.setCurrentIndex(size.findData(cfg.pet_size))
        size.currentIndexChanged.connect(lambda: app._set_size(size.currentData()))
        form.addRow("Si&ze", size)

        visible = ui.CheckBox("Show desktop pet")
        visible.setChecked(app.pet.isVisible())
        visible.setEnabled(app._has_tray)
        visible.toggled.connect(app._set_pet_visible)
        form.addRow(visible)

        animate = ui.CheckBox("Animate desktop pet")
        animate.setChecked(cfg.animate_pet)
        animate.toggled.connect(app._set_animate_pet)
        form.addRow(animate)

        options = ui.section("Monitoring", contents)
        repos = QPushButton("Watched repositories…")
        repos.clicked.connect(app._choose_repositories)
        options.addWidget(repos)
        notifications = ui.CheckBox("Show workflow status notifications")
        notifications.setChecked(cfg.notify)
        notifications.toggled.connect(app._set_notify)
        options.addWidget(notifications)

        self.automatic = None
        self.check = None
        self.update_status = None
        if app._release_repo:
            update_options = ui.section("Updates", contents)
            self.automatic = ui.CheckBox("Install updates automatically")
            self.automatic.setChecked(cfg.auto_update)
            self.automatic.toggled.connect(app._set_auto_update)
            update_options.addWidget(self.automatic)
            self.check = QPushButton("Check for updates")
            self.check.clicked.connect(lambda: app._check_updates(manual=True))
            update_options.addWidget(self.check)
            self.update_status = ui.heading("", "secondaryText")
            self.update_status.hide()
            update_options.addWidget(self.update_status)
            self.set_update_progress(app._checking_updates)

        contents.addStretch()
        footer = QHBoxLayout()
        footer.addWidget(ui.heading(f"Octopet {__version__}", "secondaryText"))
        footer.addStretch()
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.button(QDialogButtonBox.Close).setObjectName("primaryButton")
        close.rejected.connect(self.close)
        footer.addWidget(close)
        layout.addLayout(footer)

    def present(self, screen):
        self.setStyleSheet(ui.window_style())
        area = screen.availableGeometry()
        # Windows extends maximized and snapped frames past the work area by
        # their invisible resize borders, so allow a small margin.
        visible_area = area.adjusted(-16, -16, 16, 16)
        if not self.isVisible() or self.isMinimized() or (
            not self.isMaximized() and not visible_area.contains(self.frameGeometry())
        ):
            self.resize(min(self.width(), max(370, area.width() - 24)),
                        min(self.height(), max(300, area.height() - 54)))
            pos = area.center() - QPoint(self.width() // 2, self.height() // 2)
            self.move(pos)
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
        handle = self.windowHandle()
        if handle is not None:
            handle.requestActivate()

    def refresh_preview(self):
        image = self._app._art.scaled("idle", 0, 62)
        if image is not None:
            self.preview.setPixmap(QPixmap.fromImage(image))

    def set_update_progress(self, busy: bool, message: str = ""):
        if self.check is not None:
            self.automatic.setEnabled(not busy)
            self.check.setEnabled(not busy)
            self.update_status.setText("Checking for updates…" if busy else message)
            self.update_status.setVisible(busy or bool(message))


class Octopet(QObject):
    update_finished = Signal(str, bool, bool)

    def __init__(self, cfg: Config):
        super().__init__()
        self.cfg = cfg
        self._transitions = RunTransitions()
        self._pending = deque()
        self._active_by_repo: dict[str, list[Run]] = {}
        self._episode: dict[RunKey, str | None] = {}
        self._hidden_active: set[RunKey] = set()
        self._watched: list[str] = []
        self._login = ""
        self._signed_in = False
        self._repo_dialog: RepositoryDialog | None = None
        self._login_dialog: LoginDialog | None = None
        self._settings: SettingsDialog | None = None
        self._release_repo = updater.release_repository()
        self._checking_updates = False
        self._art = ArtStore()
        if type(cfg.pet_size) is not int or cfg.pet_size not in PET_SIZES:
            cfg.pet_size = 80
        icon_image = self._art.scaled("idle", 0, 64)
        icon = QIcon(QPixmap.fromImage(icon_image)) if icon_image is not None else QIcon()
        self.toast = StatusToast(self._art, cfg)
        self.toast.dismissed.connect(self._next_toast)
        self.poller = Poller(cfg)
        self.poller.updated.connect(self._on_update)
        self.poller.repositories_loaded.connect(self._on_repositories)
        self.menu = QMenu()
        self.menu.setStyleSheet(ui.window_style())
        self._create_menu()
        self.menu.aboutToShow.connect(self._refresh_menu)
        self._settings_timer = QTimer(self)
        self._settings_timer.setSingleShot(True)
        self._settings_timer.timeout.connect(self._show_settings)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setContextMenu(self.menu)
        self.tray.setToolTip("Octopet")
        self.tray.activated.connect(self._tray_activated)
        self.pet = DesktopPet(self._art, cfg, self.menu)
        self.live_cards = ActiveCards(self.pet, self._art, cfg)
        self.live_cards.dismissed.connect(self._dismiss_live)
        self.toast.set_anchor(self.pet, self.live_cards)
        self._has_tray = QSystemTrayIcon.isSystemTrayAvailable()
        if self._has_tray:
            self.tray.show()
        self.pet.setVisible(cfg.show_pet or not self._has_tray)
        self.poller.start()
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(6 * 60 * 60 * 1000)
        self._update_timer.timeout.connect(self._check_updates)
        self.update_finished.connect(self._on_update_finished)
        if self._release_repo:
            self._update_timer.start()
            QTimer.singleShot(15_000, self._check_updates)

    def _on_update(self, snapshot, watched, login, batches, error, signed_in):
        if snapshot != selection(self.cfg):
            return
        if login != self._login:
            self._transitions = RunTransitions()
            self._pending.clear()
            self._active_by_repo.clear()
            self._episode.clear()
            self._hidden_active.clear()
            self.poller.hidden_runs = frozenset()
            self.toast.hide_card()
            self._refresh_live()
        self._login, self._signed_in = login, signed_in
        if watched is not None:
            self._watched = watched
            self._transitions.retain(watched)
        self.tray.setToolTip(f"Octopet — {error}" if error else f"Octopet — {len(self._watched)} watched")
        if watched is not None:
            self._active_by_repo = {repo: runs for repo, runs in self._active_by_repo.items() if repo in watched}
        for repo, runs in batches.items():
            self._active_by_repo[repo] = [run for run in runs if run.active]
            self._hidden_active.difference_update(run.key for run in runs if not run.active)
        self.poller.hidden_runs = frozenset(self._hidden_active)
        runs = [run for repo_runs in batches.values() for run in repo_runs]
        active = [run for group in self._active_by_repo.values() for run in group]
        waiting_for_approval = {
            run.key for run in active if run.status == "waiting" or (
                any(job.status == "waiting" for job in run.jobs or ())
                and not any(job.status == "in_progress" for job in run.jobs or ())
            )
        }
        running = sum(run.status == "in_progress" and run.key not in waiting_for_approval for run in active)
        latest = max(runs, key=activity_order, default=None)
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

        if running:
            mood = "ensemble" if running > 1 else "piano"
        elif waiting_for_approval:
            mood = "approval"
        elif active:
            mood = "waiting"
        elif latest is None:
            mood = "sleep" if error else "idle" if signed_in else "auth"
        elif latest.failed or latest.conclusion == "action_required":
            mood = "failure"
        elif latest.conclusion == "success":
            mood = "success"
        else:
            mood = "idle"
        self.pet.set_mood(mood)
        if reaction:
            self.pet.react(reaction)
        for repo, repo_runs in batches.items():
            changes = self._transitions.changes(repo, repo_runs)
            if self.cfg.notify:
                self._pending.extend(change for change in changes if not change[0].active)
        self._refresh_live()
        self._next_toast()

    def _refresh_live(self):
        chosen = []
        if self.cfg.notify:
            for group in self._active_by_repo.values():
                run = active_run(group, self._hidden_active)
                if run is not None:
                    chosen.append(run)
            chosen.sort(key=run_order, reverse=True)
        self.live_cards.update_runs(chosen)

    def _dismiss_live(self, key: RunKey):
        self._hidden_active.add(key)
        self.poller.hidden_runs = frozenset(self._hidden_active)
        self._refresh_live()
        self.poller.refresh()

    def _next_toast(self):
        if self._pending and not self.toast.isVisible():
            self.toast.present(*self._pending.popleft())

    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.menu.popup(QCursor.pos())

    def _create_menu(self):
        self.menu.addAction("Settings…", self._queue_settings)
        self.menu.addAction("Refresh now", self.poller.refresh)
        self._check_update_action = self.menu.addAction(
            "Check for updates…", lambda: self._check_updates(manual=True)
        )
        self.menu.addSeparator()
        self._account_action = self.menu.addAction("Sign in with GitHub…", self._switch_account)
        self.menu.addAction("Quit", QApplication.quit)

    def _refresh_menu(self):
        self._check_update_action.setVisible(bool(self._release_repo))
        self._check_update_action.setEnabled(not self._checking_updates)
        self._account_action.setText(f"Sign out (@{self._login})" if self._signed_in else "Sign in with GitHub…")

    def _switch_account(self):
        if self._signed_in:
            self._sign_out()
        else:
            self._sign_in()

    def _queue_settings(self):
        self.menu.close()
        # Give the native tray popup time to release its mouse and focus grab.
        self._settings_timer.start(40)

    def _show_settings(self):
        if self._settings is None:
            self._settings = SettingsDialog(self)
            self._settings.setWindowIcon(self.tray.icon())
            self._settings.finished.connect(self._settings_closed)
        screen = QGuiApplication.screenAt(QCursor.pos()) or self.pet.screen()
        self._settings.present(screen)

    def _settings_closed(self):
        self._settings = None

    def _set_animate_pet(self, enabled: bool):
        self.cfg.animate_pet = enabled
        self.pet.set_animation(enabled)
        self.cfg.save()

    def _set_size(self, size: int):
        self.cfg.pet_size = size
        self.pet.refresh_appearance()
        self.cfg.save()

    def _set_pet_visible(self, enabled: bool):
        self.cfg.show_pet = enabled
        self.pet.setVisible(enabled)
        self.cfg.save()

    def _set_auto_update(self, enabled: bool):
        self.cfg.auto_update = enabled
        self.cfg.save()
        if enabled:
            self._check_updates()

    def _check_updates(self, manual: bool = False):
        if self._checking_updates or not self._release_repo or (not manual and not self.cfg.auto_update):
            return
        self._checking_updates = True
        if self._settings is not None:
            self._settings.set_update_progress(True)
        threading.Thread(target=self._download_update, args=(manual,), daemon=True).start()

    def _download_update(self, manual: bool):
        stage = None
        log = config_path().with_name("updates.log")
        try:
            release = updater.latest_release(self._release_repo)
            if release is None:
                self.update_finished.emit("No newer release found.", manual, False)
                return
            target = Path(sys.executable).resolve()
            stage = updater.download(release, target)
            updater.install(release, stage, target, log)
            self.update_finished.emit("", manual, True)
        except Exception as error:
            if stage is not None:
                shutil.rmtree(stage, ignore_errors=True)
            try:
                log.parent.mkdir(parents=True, exist_ok=True)
                with log.open("a", encoding="utf-8") as stream:
                    stream.write(f"{datetime.now(timezone.utc).isoformat()} {error}\n")
            except OSError:
                pass
            self.update_finished.emit(f"Update failed: {error}", manual, False)

    def _on_update_finished(self, message: str, manual: bool, restart: bool):
        self._checking_updates = False
        if self._settings is not None:
            self._settings.set_update_progress(False, message if manual else "")
        if restart:
            QApplication.quit()
        elif manual and (self._settings is None or not self._settings.isVisible()):
            QMessageBox.information(None, "Octopet", message)

    def _set_notify(self, enabled: bool):
        self.cfg.notify = enabled
        self.cfg.save()
        if not enabled:
            self._pending.clear()
            self.toast.hide_card()
        self._refresh_live()
        if enabled:
            self.poller.refresh()

    def _sign_in(self):
        if self._login_dialog is None or not self._login_dialog.isVisible():
            self._login_dialog = LoginDialog(self.cfg)
            self._login_dialog.signed_in.connect(self.poller.refresh)
            self._login_dialog.show()
        self._login_dialog.raise_()
        self._login_dialog.activateWindow()

    def _sign_out(self):
        auth.clear_token()
        self.poller.refresh()

    def _choose_repositories(self):
        if self._repo_dialog is None:
            self._repo_dialog = RepositoryDialog(self.cfg, self._watched)
            if self._settings is not None and self._settings.isVisible():
                self._repo_dialog.setParent(self._settings, self._repo_dialog.windowFlags())
                self._repo_dialog.setWindowModality(Qt.WindowModal)
            self._repo_dialog.finished.connect(self._repositories_closed)
            self._repo_dialog.show()
            self.poller.load_repositories()
        self._repo_dialog.raise_()
        self._repo_dialog.activateWindow()

    def _on_repositories(self, repos: list[str], error: str):
        if self._repo_dialog:
            self._repo_dialog.set_repositories(repos, error)

    def _repositories_closed(self, result: int):
        dialog = self._repo_dialog
        self._repo_dialog = None
        if result == QDialog.Accepted:
            old_selection = selection(self.cfg)
            self.cfg.repos = dialog.checked_repositories()
            self.cfg.watch_recent = dialog.recent.isChecked()
            self.cfg.save()
            if selection(self.cfg) != old_selection:
                self._transitions.retain(self._watched if self.cfg.use_recent_repos else self.cfg.repos)
                self._pending.clear()
                self._active_by_repo = {repo: runs for repo, runs in self._active_by_repo.items()
                                        if repo in (self._watched if self.cfg.use_recent_repos else self.cfg.repos)}
                self.toast.hide_card()
                self._refresh_live()
            self.poller.refresh()
        dialog.deleteLater()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Octopet")
    app.setQuitOnLastWindowClosed(False)
    octopet = Octopet(Config.load())
    app.aboutToQuit.connect(octopet.poller.stop)
    sys.exit(app.exec())
