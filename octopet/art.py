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
DESKTOP_FACE_HEIGHT: float = SPRITES["desktop_face"]["height"]
DEFAULT_FACE = [tuple(face) for face in SPRITES["default_face"]]
FACES = {pose: [tuple(face) for face in faces] for pose, faces in SPRITES["faces"].items()}
DROP: dict[str, list[float]] = SPRITES.get("drop", {})
EFFECTS: dict = SPRITES["effects"]
# Moods drawn with another mood's pose.
ALIASES = {"cancelled": "sleep"}


# Keep the warm face and neutral charcoal fur readable on a dark desktop.
FUR = (15, 16, 19)
FACE = (242, 191, 170)


def match_palette(image: QImage, palette: dict) -> QImage:
    """Match the character colors while preserving transparency and texture."""
    image = image.convertToFormat(QImage.Format_RGBA8888)
    dark_delta = tuple(target - source for target, source in zip(FUR, palette["fur"]))
    face_delta = tuple(target - source for target, source in zip(FACE, palette["face"]))
    for y in range(image.height()):
        row = image.scanLine(y)
        for x in range(image.width()):
            offset = x * 4
            r, g, b, a = row[offset:offset + 4]
            if not a:
                continue
            high = max(r, g, b)
            if high < 72 and high - min(r, g, b) < 18:
                strength = min(1.0, (72 - high) / 34)
                delta = dark_delta
            elif 185 < r and 116 < g < 228 and 90 < b < 217 and 17 < r - g < 83 and 8 < g - b < 43:
                strength = 1.0
                delta = face_delta
            else:
                continue
            for channel, value in enumerate((r, g, b)):
                row[offset + channel] = min(255, max(0, round(value + strength * delta[channel])))
    return image


class ArtStore:
    def __init__(self):
        self.images: dict[str, list[QImage]] = {}
        self._palettes: dict[str, dict] = {}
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
                    self._palettes[pose] = entry["palette"]

    def scaled(self, pose: str, frame: int, size: int) -> QImage | None:
        pose = ALIASES.get(pose, pose)
        if pose not in self.images:
            pose = "idle"
        images = self.images.get(pose)
        if not images:
            return None
        image = images[frame % len(images)].scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return match_palette(image, self._palettes[pose])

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
        x, y, width, height = faces[frame % len(faces)]
        scale_x = DESKTOP_FACE_WIDTH / width
        scale_y = DESKTOP_FACE_HEIGHT / height
        unit = size / REFERENCE_SIZE
        drops = DROP.get(pose)
        drop = drops[frame % len(drops)] if drops else 0
        target = QRectF(
            (DESKTOP_FACE_X - x * scale_x) * unit,
            (DESKTOP_FACE_Y + drop - y * scale_y) * unit,
            REFERENCE_SIZE * scale_x * unit,
            REFERENCE_SIZE * scale_y * unit,
        )
        canvas = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
        canvas.fill(Qt.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(target, source)
        painter.end()
        return match_palette(canvas, self._palettes[pose])
