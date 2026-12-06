"""Load the Classic Octocat sprite sheets."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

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


# Only the piano and playing tentacles come from the wide scene cels.
# The head and expressions always come from the same portrait sheet.
PIANO_EXPRESSIONS = {
    "piano": (("idle", 0),),
    "waiting": (("idle", 0), ("glance", 1)),
    "approval": (("glance", 1),),
    "ensemble": (("idle", 0),),
    "wrong_note": (("failure", 0), ("idle", 0)),
    "chord": (("idle", 0), ("success", 1)),
    "bow": (("sleep", 0), ("success", 1)),
}

# Points are on the same 224 px coordinate system as the portrait. Draw the
# moving tentacle behind the portrait, leaving the face, feet and pool intact.
GESTURES = {
    "stretch": (
        ((64, 139), (58, 127), (33, 144), (19, 132)),
        ((94, 139), (102, 127), (122, 145), (137, 132)),
    ),
    "ear": (((97, 142), (140, 138), (139, 79), (112, 59)),),
    "wave": (((96, 142), (118, 143), (145, 113), (130, 94)),),
    "raised": (
        ((61, 135), (42, 133), (20, 118), (27, 101)),
        ((95, 135), (114, 133), (136, 117), (129, 101)),
    ),
}


def gesture_path(points, raised: bool = False) -> QPainterPath:
    start, first, second, tip = (QPointF(*point) for point in points)
    if raised:
        second += QPointF(8, 12)
        tip += QPointF(13, 9)
    path = QPainterPath(start)
    path.cubicTo(first, second, tip)
    return path


def paint_gesture(painter: QPainter, pose: str, frame: int):
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(*FUR), 10.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    for points in GESTURES[pose]:
        painter.drawPath(gesture_path(points, raised=pose == "wave" and frame % 2 == 1))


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
        if pose in ("stretch", "ear", "wave"):
            return self._gesture_frame(pose, frame, size)
        if pose in PIANO_EXPRESSIONS and pose in self.images:
            return self._piano_frame(pose, frame, size)
        return self._aligned_frame(pose, frame, size)

    def _gesture_frame(self, pose: str, frame: int, size: int) -> QImage | None:
        portrait = self._aligned_frame("idle", 0, size)
        if portrait is None:
            return None
        canvas = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
        canvas.fill(Qt.transparent)
        painter = QPainter(canvas)
        painter.save()
        unit = size / REFERENCE_SIZE
        painter.scale(unit, unit)
        paint_gesture(painter, pose, frame)
        painter.restore()
        painter.drawImage(0, 0, portrait)
        painter.end()
        return canvas

    def _piano_frame(self, pose: str, frame: int, size: int) -> QImage | None:
        scene = self._aligned_frame(pose, frame, size)
        expressions = PIANO_EXPRESSIONS[pose]
        head = self._aligned_frame(*expressions[frame % len(expressions)], size)
        if scene is None or head is None:
            return scene
        low_bow = pose == "bow" and frame % len(self.images[pose]) == 0
        cut = QPainterPath(QPointF(0, 0))
        if low_bow:
            cut.lineTo(132, 0)
            cut.lineTo(132, 97)
            cut.lineTo(119, 143)
            cut.lineTo(98, 154)
            cut.lineTo(0, 154)
        else:
            cut.lineTo(139, 0)
            cut.lineTo(139, 76)
            cut.lineTo(128, 112)
            cut.lineTo(122, 125)
            cut.lineTo(0, 125)
        cut.closeSubpath()
        scene = scene.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        painter = QPainter(scene)
        unit = size / REFERENCE_SIZE
        painter.scale(unit, unit)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        painter.fillPath(cut, Qt.black)
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        # Join the shared head's neck to the seat-and-tentacle layer.
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(*FUR))
        neck_y = 142 if low_bow else 114
        painter.drawRoundedRect(QRectF(62, neck_y, 29, 27), 8, 8)
        if pose == "chord" and frame % len(self.images[pose]):
            paint_gesture(painter, "raised", 0)
        top = 29 if low_bow else 0
        painter.drawImage(QRectF(0, top, REFERENCE_SIZE, 125), head, QRectF(0, 0, size, 125 * unit))
        if pose == "approval":
            painter.setPen(QPen(QColor("#e3b341"), 3, Qt.SolidLine, Qt.RoundCap))
            mark = QPainterPath(QPointF(126, 51))
            mark.cubicTo(126, 43, 139, 43, 139, 50)
            mark.cubicTo(139, 55, 132, 54, 132, 61)
            painter.drawPath(mark)
            painter.drawPoint(QPointF(132, 67))
        elif pose == "waiting" and frame % len(self.images[pose]):
            painter.setBrush(QColor("#f3d68f"))
            painter.drawEllipse(QPointF(133, 57), 10, 10)
            painter.setPen(QPen(QColor(*FUR), 2, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPointF(133, 52), QPointF(133, 57))
            painter.drawLine(QPointF(133, 57), QPointF(137, 57))
        painter.end()
        return scene

    def _aligned_frame(self, pose: str, frame: int, size: int) -> QImage | None:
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
