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

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from . import __version__, auth, sprites, updater
from .animation import CELEBRATION_SECONDS, EFFECT_MOODS, paint_effect, pose
from .art import DEFAULT_SKIN, SKINS, ArtStore
from .config import Config, config_path, resolve_token
from .github import AuthRequired, GitHubClient, GitHubError, Run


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
                for repo in watched or []:
                    try:
                        batches[repo] = self._client.runs(repo)
                    except AuthRequired:
                        raise
                    except GitHubError as e:
                        error = str(e)
            except AuthRequired as e:
                self._login, error = "", str(e)
            except GitHubError as e:
                error = str(e)
            except Exception as e:
                error = f"{type(e).__name__}: {e}"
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
        self.setStyleSheet(
            "QDialog{background:#0d1117;color:#e6edf3}"
            "QLabel{color:#e6edf3;font-size:13px}"
            "QPushButton{background:#238636;color:white;border:none;border-radius:6px;padding:7px 14px;font-weight:600}"
            "QPushButton:hover{background:#2ea043}"
            "QPushButton:disabled{background:#21262d;color:#6e7681}"
            "QPushButton#secondary{background:#21262d;border:1px solid #30363d}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)
        self.info = QLabel("Requesting a sign-in code from GitHub…")
        self.info.setWordWrap(True)
        self.code = QLabel("")
        self.code.setAlignment(Qt.AlignCenter)
        self.code.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.code.setStyleSheet(
            "font-family:Consolas,Menlo,monospace;font-size:30px;font-weight:700;letter-spacing:4px;"
            "background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px"
        )
        self.code.hide()
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color:#8b949e;font-size:12px")
        buttons = QHBoxLayout()
        self.open_btn = QPushButton("Copy code && open GitHub")
        self.open_btn.clicked.connect(self._open)
        self.open_btn.setEnabled(False)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondary")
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
        self.status.setText(f"Waiting for approval at {uri} …")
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
        self.resize(410, 430)
        layout = QVBoxLayout(self)
        self.recent = QCheckBox(f"Automatically watch the {cfg.auto_repos} most recently pushed repositories")
        self.recent.setChecked(cfg.use_recent_repos)
        layout.addWidget(self.recent)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter repositories")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.repos = QListWidget()
        layout.addWidget(self.repos)
        self.message = QLabel("Loading repositories…")
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        row = QHBoxLayout()
        self.manual = QLineEdit()
        self.manual.setPlaceholderText("owner/repository")
        self.manual.returnPressed.connect(self._add_manual)
        row.addWidget(self.manual)
        self.add = QPushButton("Add")
        self.add.clicked.connect(self._add_manual)
        row.addWidget(self.add)
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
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


def run_order(run: Run) -> tuple[datetime, int]:
    return run.created or run.started or datetime.min.replace(tzinfo=timezone.utc), run.id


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
            self._started = time.monotonic()
            self._render_frame()

    def set_animation(self, enabled: bool):
        self._started = time.monotonic()
        self._timer.stop()
        if enabled and self.isVisible():
            self._timer.start()
        self._render_frame()
        self.update()

    def _tick(self):
        self._render_frame()
        if self._mood in EFFECT_MOODS and (
            self._mood != "success" or time.monotonic() - self._started < CELEBRATION_SECONDS + 0.15
        ):
            self.update()

    def _render_frame(self):
        elapsed = time.monotonic() - self._started
        key = pose(self._mood, elapsed, self._art) if self._cfg.animate_pet else (self._mood, 0)
        frame = key[1]
        if key == self._displayed:
            return
        if key not in self._frames:
            image = self._art.scaled(self._cfg.pet_skin, *key, self.width())
            if image is not None:
                pixmap = QPixmap.fromImage(image)
            else:
                pixmap = QPixmap(self.size())
                pixmap.fill(Qt.transparent)
                painter = QPainter(pixmap)
                pixel = self.width() / 36
                sprites.paint_pet(painter, (self.width() - sprites.GRID_W * pixel) / 2,
                                  (self.height() - sprites.GRID_H * pixel) / 2, pixel,
                                  tentacle_frame=frame)
                painter.end()
            self._frames[key] = pixmap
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
            paint_effect(painter, self._mood, time.monotonic() - self._started, self.width())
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
            screen = QGuiApplication.screenAt(event.globalPosition().toPoint()) or self.screen()
            self._remember_position(self.pos(), screen)
            self._cfg.save()
        else:
            self._menu.popup(event.globalPosition().toPoint())

    def contextMenuEvent(self, event):
        self._menu.popup(event.globalPos())


class StatusToast(QWidget):
    dismissed = Signal()

    def __init__(self, art: ArtStore, cfg: Config):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setWindowTitle("Octopet")
        self.setFixedSize(256, 66)
        self.setStyleSheet("StatusToast{background:#161b22} QLabel{color:#e6edf3}")
        self.setAttribute(Qt.WA_StyledBackground)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        self.icon = QLabel()
        self.icon.setFixedSize(36, 36)
        layout.addWidget(self.icon)
        labels = QVBoxLayout()
        labels.setSpacing(3)
        self.name = QLabel()
        self.name.setTextFormat(Qt.PlainText)
        self.name.setStyleSheet("font-weight:600")
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        labels.addWidget(self.name)
        labels.addWidget(self.status)
        layout.addLayout(labels, 1)
        self._art = art
        self._cfg = cfg
        self._mood = "idle"
        self._url = ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)

    def present(self, run: Run, old_status: str | None):
        def readable(status: str) -> str:
            return status.replace("_", " ").capitalize()

        current = readable(run.conclusion or run.status)
        transition = f"{readable(old_status)} → {current}" if old_status else current
        name = f"{run.repo.split('/')[-1]} · {run.workflow}"
        self.name.setText(self.name.fontMetrics().elidedText(name, Qt.ElideRight, 194))
        self.name.setToolTip(f"{run.repo} · {run.workflow}")
        self.status.setText(self.status.fontMetrics().elidedText(transition, Qt.ElideRight, 194))
        if run.failed or run.conclusion == "action_required":
            mood, color = "failure", "#ff7b72"
        elif run.conclusion == "success":
            mood, color = "success", "#56d364"
        elif run.active:
            mood, color = "running", "#e3b341"
        else:
            mood, color = "idle", "#b1bac4"
        self.status.setStyleSheet(f"color:{color}")
        self._mood = mood
        self.refresh_skin()
        self._url = run.url
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        corner = screen.availableGeometry().bottomRight()
        self.move(corner.x() - self.width() - 10, corner.y() - self.height() - 10)
        self.show()
        self.raise_()
        self._timer.start(5500)

    def refresh_skin(self):
        art = self._art.scaled(self._cfg.pet_skin, self._mood, 0, 36)
        if art is not None:
            self.icon.setPixmap(QPixmap.fromImage(art))

    def dismiss(self):
        self._timer.stop()
        self.hide()
        self.dismissed.emit()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._url:
            webbrowser.open(self._url)
            self.dismiss()


class SettingsDialog(QDialog):
    def __init__(self, app: Octopet):
        super().__init__()
        self.setWindowTitle("Octopet Settings")
        self.setMinimumWidth(360)
        cfg = app.cfg
        layout = QVBoxLayout(self)

        appearance = QGroupBox("Appearance")
        form = QFormLayout(appearance)
        skin = QComboBox()
        for key, (label, _, _) in SKINS.items():
            if app._art.available(key):
                skin.addItem(label, key)
                if key == "gopher":
                    skin.setItemData(skin.count() - 1, "Go Gopher by Renée French (CC BY 4.0).", Qt.ToolTipRole)
        index = skin.findData(cfg.pet_skin)
        if index >= 0:
            skin.setCurrentIndex(index)
        skin.setEnabled(skin.count() > 0)
        skin.currentIndexChanged.connect(lambda: app._set_skin(skin.currentData()))
        form.addRow("Skin", skin)

        size = QComboBox()
        for pixels, label in PET_SIZES.items():
            size.addItem(f"{label} ({pixels} px)", pixels)
        size.setCurrentIndex(size.findData(cfg.pet_size))
        size.currentIndexChanged.connect(lambda: app._set_size(size.currentData()))
        form.addRow("Size", size)

        visible = QCheckBox("Show desktop pet")
        visible.setChecked(app.pet.isVisible())
        visible.setEnabled(app._has_tray)
        visible.toggled.connect(app._set_pet_visible)
        form.addRow(visible)

        animate = QCheckBox("Animate desktop pet")
        animate.setChecked(cfg.animate_pet)
        animate.toggled.connect(app._set_animate_pet)
        form.addRow(animate)
        layout.addWidget(appearance)

        monitoring = QGroupBox("Monitoring")
        options = QVBoxLayout(monitoring)
        repos = QPushButton("Watched repositories…")
        repos.clicked.connect(app._choose_repositories)
        options.addWidget(repos)
        notifications = QCheckBox("Show workflow status notifications")
        notifications.setChecked(cfg.notify)
        notifications.toggled.connect(app._set_notify)
        options.addWidget(notifications)
        layout.addWidget(monitoring)

        self.automatic = None
        self.check = None
        self.update_status = None
        if app._release_repo:
            updates = QGroupBox("Updates")
            update_options = QVBoxLayout(updates)
            self.automatic = QCheckBox("Install updates automatically")
            self.automatic.setChecked(cfg.auto_update)
            self.automatic.toggled.connect(app._set_auto_update)
            update_options.addWidget(self.automatic)
            self.check = QPushButton("Check for updates")
            self.check.clicked.connect(lambda: app._check_updates(manual=True))
            update_options.addWidget(self.check)
            self.update_status = QLabel()
            self.update_status.setTextFormat(Qt.PlainText)
            self.update_status.setWordWrap(True)
            self.update_status.hide()
            update_options.addWidget(self.update_status)
            self.set_update_progress(app._checking_updates)
            layout.addWidget(updates)

        footer = QHBoxLayout()
        footer.addWidget(QLabel(f"Octopet {__version__}"))
        footer.addStretch()
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.close)
        footer.addWidget(close)
        layout.addLayout(footer)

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
        self._watched: list[str] = []
        self._login = ""
        self._signed_in = False
        self._repo_dialog: RepositoryDialog | None = None
        self._login_dialog: LoginDialog | None = None
        self._settings: SettingsDialog | None = None
        self._art = ArtStore()
        if not isinstance(cfg.pet_skin, str) or not self._art.available(cfg.pet_skin):
            cfg.pet_skin = DEFAULT_SKIN
        if type(cfg.pet_size) is not int or cfg.pet_size not in PET_SIZES:
            cfg.pet_size = 80
        icon_pixels = QPixmap(56, 52)
        icon_pixels.fill(Qt.transparent)
        painter = QPainter(icon_pixels)
        sprites.paint_pet(painter, 2, 2, 2)
        painter.end()
        icon = QIcon(icon_pixels)
        self.toast = StatusToast(self._art, cfg)
        self.toast.dismissed.connect(self._next_toast)
        self.poller = Poller(cfg)
        self.poller.updated.connect(self._on_update)
        self.poller.repositories_loaded.connect(self._on_repositories)
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self._fill_menu)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setContextMenu(self.menu)
        self.tray.setToolTip("Octopet")
        self.tray.activated.connect(self._tray_activated)
        self.pet = DesktopPet(self._art, cfg, self.menu)
        self._has_tray = QSystemTrayIcon.isSystemTrayAvailable()
        if self._has_tray:
            self.tray.show()
        self.pet.setVisible(cfg.show_pet or not self._has_tray)
        self.poller.start()
        self._release_repo = updater.release_repository()
        self._checking_updates = False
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
            self.toast.dismiss()
        self._login, self._signed_in = login, signed_in
        if watched is not None:
            self._watched = watched
            self._transitions.retain(watched)
        self.tray.setToolTip(f"Octopet — {error}" if error else f"Octopet — {len(self._watched)} watched")
        runs = [run for repo_runs in batches.values() for run in repo_runs]
        latest = max(runs, key=run_order, default=None)
        if latest is None:
            mood = "sleep" if error else "idle" if signed_in else "auth"
        elif latest.active:
            mood = "running"
        elif latest.failed or latest.conclusion == "action_required":
            mood = "failure"
        elif latest.conclusion == "success":
            mood = "success"
        else:
            mood = "idle"
        self.pet.set_mood(mood)
        for repo, runs in batches.items():
            changes = self._transitions.changes(repo, runs)
            if self.cfg.notify:
                self._pending.extend(changes)
        self._next_toast()

    def _next_toast(self):
        if self._pending and not self.toast.isVisible():
            self.toast.present(*self._pending.popleft())

    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.menu.popup(QCursor.pos())

    def _fill_menu(self):
        self.menu.clear()
        self.menu.addAction("Settings…", self._show_settings)
        self.menu.addAction("Refresh now", self.poller.refresh)
        if self._release_repo:
            check = self.menu.addAction("Check for updates…", lambda: self._check_updates(manual=True))
            check.setEnabled(not self._checking_updates)
        self.menu.addSeparator()
        if self._signed_in:
            self.menu.addAction(f"Sign out (@{self._login})", self._sign_out)
        else:
            self.menu.addAction("Sign in with GitHub…", self._sign_in)
        self.menu.addAction("Quit", QApplication.quit)

    def _show_settings(self):
        if self._settings is None:
            self._settings = SettingsDialog(self)
        self._settings.show()
        self._settings.raise_()
        self._settings.activateWindow()

    def _set_animate_pet(self, enabled: bool):
        self.cfg.animate_pet = enabled
        self.pet.set_animation(enabled)
        self.cfg.save()

    def _set_skin(self, skin: str):
        self.cfg.pet_skin = skin
        self.pet.refresh_appearance()
        self.toast.refresh_skin()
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
            self.toast.dismiss()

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
                self.toast.dismiss()
            self.poller.refresh()
        dialog.deleteLater()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Octopet")
    app.setQuitOnLastWindowClosed(False)
    octopet = Octopet(Config.load())
    app.aboutToQuit.connect(octopet.poller.stop)
    sys.exit(app.exec())
