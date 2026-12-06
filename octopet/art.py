"""Load the Classic Octocat sprite sheets."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter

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


# Face measurements for the 224 px source cels: center x, center y, width.
# The bow intentionally lowers the head while the window stays anchored.
REFERENCE_SIZE = 224
DESKTOP_FACE_X = 78
DESKTOP_FACE_Y = 92
DESKTOP_FACE_WIDTH = 77
PORTRAIT = ((120.5, 88, 118),)
LANDMARKS = {
    "piano": ((70, 92, 89),),
    "waiting": ((78.5, 117.5, 74), (80, 116.5, 73)),
    "approval": ((80.5, 114, 74), (76.5, 113.5, 72)),
    "ensemble": ((78.5, 118.5, 74),),
    "wrong_note": ((79.5, 118.5, 74), (79, 118.5, 75)),
    "chord": ((78.5, 118.5, 74), (74.5, 113.5, 74)),
    "bow": ((80.5, 147, 74), (79.5, 111.5, 78)),
    "stretch": ((110.5, 125, 86),),
    "ear": ((110.5, 125, 86),),
    "wave": ((110.5, 125, 86),),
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


    def desktop_frame(self, pose: str, frame: int, size: int) -> QImage | None:
        images = self.images.get(pose)
        if not images:
            pose = "idle"
            images = self.images.get(pose)
        if not images:
            return None
        source = images[frame % len(images)]
        landmarks = LANDMARKS.get(pose, PORTRAIT)
        x, y, width = landmarks[frame % len(landmarks)]
        scale = DESKTOP_FACE_WIDTH / width
        unit = size / REFERENCE_SIZE
        bow_depth = 29 if pose == "bow" and frame % len(images) == 0 else 0
        target = QRectF(
            (DESKTOP_FACE_X - x * scale) * unit,
            (DESKTOP_FACE_Y + bow_depth - y * scale) * unit,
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
