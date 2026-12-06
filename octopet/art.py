"""Load the cat's transparent, pre-aligned animation frames."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage

ASSETS = Path(__file__).resolve().parent / "assets"
SPRITES = json.loads((ASSETS / "sprites.json").read_text(encoding="utf-8"))
REFERENCE_SIZE: int = SPRITES["reference_size"]
DESKTOP_FACE_X: float = SPRITES["desktop_face_x"]
DESKTOP_FACE_Y: float = SPRITES["desktop_face_y"]
EFFECTS: dict = SPRITES["effects"]
ALIASES = {"cancelled": "sleep"}


class ArtStore:
    def __init__(self):
        self.images: dict[str, list[QImage]] = {}
        for entry in SPRITES["sheets"]:
            rows = entry["rows"]
            sheet = QImage(str(ASSETS / entry["file"]))
            if sheet.size().toTuple() != (REFERENCE_SIZE * len(rows[0]), REFERENCE_SIZE * len(rows)):
                continue
            for row, poses in enumerate(rows):
                for column, pose in enumerate(poses):
                    image = sheet.copy(column * REFERENCE_SIZE, row * REFERENCE_SIZE, REFERENCE_SIZE, REFERENCE_SIZE)
                    self.images.setdefault(pose, []).append(image)

    def _frame(self, pose: str, frame: int) -> QImage | None:
        images = self.images.get(ALIASES.get(pose, pose)) or self.images.get("idle")
        return images[frame % len(images)] if images else None

    def scaled(self, pose: str, frame: int, size: int) -> QImage | None:
        image = self._frame(pose, frame)
        if image is None:
            return None
        # Crop the desktop padding so the icon uses the available space.
        icon = image.copy(QRect(0, 30, 300, 270))
        return icon.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)

    def desktop_frame(self, pose: str, frame: int, size: int) -> QImage | None:
        image = self._frame(pose, frame)
        if image is None:
            return None
        return image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
