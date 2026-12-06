"""Load the Classic Octocat sprite sheets."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter

ASSETS = Path(__file__).resolve().parent / "assets"

# Sheet layout, face measurements and effect positions live next to the
# images they describe; see the comment at the top of sprites.json.
SPRITES = json.loads((ASSETS / "sprites.json").read_text(encoding="utf-8"))
REFERENCE_SIZE: int = SPRITES["reference_size"]
DESKTOP_FACE_X: float = SPRITES["desktop_face"]["x"]
DESKTOP_FACE_Y: float = SPRITES["desktop_face"]["y"]
DESKTOP_FACE_WIDTH: float = SPRITES["desktop_face"]["width"]
DEFAULT_FACE = [tuple(face) for face in SPRITES["default_face"]]
FACES = {pose: [tuple(face) for face in faces] for pose, faces in SPRITES["faces"].items()}
DROP: dict[str, list[float]] = SPRITES.get("drop", {})
EFFECTS: dict = SPRITES["effects"]
# Moods drawn with another mood's pose.
ALIASES = {"cancelled": "sleep"}


class ArtStore:
    def __init__(self):
        self.images: dict[str, list[QImage]] = {}
        for entry in SPRITES["sheets"]:
            rows = entry["rows"]
            sheet = QImage(str(ASSETS / entry["file"]))
            columns = len(rows[0])
            size = sheet.width() // columns
            if not size or sheet.width() != size * columns or sheet.height() != size * len(rows):
                continue
            for row, poses in enumerate(rows):
                for column, pose in enumerate(poses):
                    image = sheet.copy(column * size, row * size, size, size)
                    self.images.setdefault(pose, []).append(image)

    def scaled(self, pose: str, frame: int, size: int) -> QImage | None:
        pose = ALIASES.get(pose, pose)
        images = self.images.get(pose) or self.images.get("idle")
        if not images:
            return None
        return images[frame % len(images)].scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)

    def desktop_frame(self, pose: str, frame: int, size: int) -> QImage | None:
        pose = ALIASES.get(pose, pose)
        images = self.images.get(pose)
        if not images:
            pose = "idle"
            images = self.images.get(pose)
        if not images:
            return None
        source = images[frame % len(images)]
        faces = FACES.get(pose, DEFAULT_FACE)
        x, y, width = faces[frame % len(faces)]
        scale = DESKTOP_FACE_WIDTH / width
        unit = size / REFERENCE_SIZE
        drops = DROP.get(pose)
        drop = drops[frame % len(drops)] if drops else 0
        target = QRectF(
            (DESKTOP_FACE_X - x * scale) * unit,
            (DESKTOP_FACE_Y + drop - y * scale) * unit,
            REFERENCE_SIZE * scale * unit,
            REFERENCE_SIZE * scale * unit,
        )
        canvas = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
        canvas.fill(Qt.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(target, source)
        painter.end()
        return canvas
