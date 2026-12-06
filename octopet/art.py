"""Load the Classic Octocat sprite sheets."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

ASSETS = Path(__file__).resolve().parent / "assets"

# Each row lists the animation pose stored in its cells, in playback order.
SHEETS = {
    "classic-octocat-sprites.png": (
        ("auth", "auth", "sleep", "sleep"),
        ("idle", "idle", "glance", "glance"),
        ("success", "success", "failure", "failure"),
    ),
    "classic-piano-sprites.png": (("piano", "piano"), ("piano", "piano")),
    "classic-extra-sprites.png": (
        ("waiting", "waiting", "approval", "approval"),
        ("ensemble", "ensemble", "wrong_note", "wrong_note"),
        ("chord", "chord", "bow", "bow"),
        ("stretch", "ear", "wave", "wave"),
    ),
}


class ArtStore:
    def __init__(self):
        self.images: dict[str, list[QImage]] = {}
        for filename, rows in SHEETS.items():
            sheet = QImage(str(ASSETS / filename))
            columns = len(rows[0])
            size = sheet.width() // columns
            if not size or sheet.width() != size * columns or sheet.height() != size * len(rows):
                continue
            for row, poses in enumerate(rows):
                for column, pose in enumerate(poses):
                    image = sheet.copy(column * size, row * size, size, size)
                    self.images.setdefault(pose, []).append(image)

    def scaled(self, pose: str, frame: int, size: int) -> QImage | None:
        images = self.images.get(pose) or self.images.get("idle")
        if not images:
            return None
        return images[frame % len(images)].scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
