"""Sprite timing and small effects that leave the pet anchored."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF

from .art import ArtStore

CELEBRATION_SECONDS = 2.25
EFFECT_MOODS = ("piano", "running", "success", "failure", "sleep")


def pose(mood: str, elapsed: float, art: ArtStore) -> tuple[str, int]:
    if mood == "idle":
        phase = elapsed % 7
        if 2.5 <= phase < 3.15:
            return "running", 0
        if 4.5 <= phase < 5.15:
            return "running", 1
        return "idle", int(6.65 <= phase < 6.85)
    return mood, art.frame(mood, elapsed)


def paint_effect(painter: QPainter, mood: str, elapsed: float, size: int):
    if mood not in EFFECT_MOODS or (mood == "success" and elapsed >= CELEBRATION_SECONDS):
        return
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size, size)
    painter.setPen(Qt.NoPen)

    if mood == "piano":
        for i in range(2):
            phase = (elapsed / 1.35 + i * 0.5) % 1
            color = QColor(("#a4aaff", "#e3b341")[i])
            color.setAlphaF(0.92 * math.sin(math.pi * phase))
            x = 0.55 + i * 0.12 + 0.07 * phase
            y = 0.38 - phase * 0.25
            painter.setBrush(color)
            painter.drawEllipse(QPointF(x, y), 0.023, 0.016)
            painter.setPen(QPen(color, 0.014, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPointF(x + 0.018, y), QPointF(x + 0.018, y - 0.075))
            painter.drawLine(QPointF(x + 0.018, y - 0.075), QPointF(x + 0.051, y - 0.057))
            painter.setPen(Qt.NoPen)

    elif mood == "running":
        lead = int(elapsed * 7) % 3
        for i in range(3):
            color = QColor("#e3b341")
            color.setAlphaF((1.0, 0.38, 0.18)[(lead - i) % 3])
            painter.setBrush(color)
            painter.drawEllipse(QPointF(0.79 + i * 0.064, 0.19), 0.018, 0.018)

    elif mood == "success":
        for i, (x, y) in enumerate(((0.16, 0.26), (0.84, 0.24), (0.23, 0.12))):
            phase = (elapsed - i * 0.18) / 1.55
            if not 0 < phase < 1:
                continue
            radius = 0.047 * math.sin(math.pi * phase)
            y -= phase * 0.10
            center = QPointF(x, y)
            painter.setBrush(QColor(("#ffd76a", "#a2e8bb", "#fff0b3")[i]))
            painter.setOpacity(1.0 - phase * 0.7)
            points = []
            for point in range(8):
                angle = point * math.pi / 4
                length = radius if point % 2 == 0 else radius * 0.35
                points.append(center + QPointF(math.cos(angle) * length, math.sin(angle) * length))
            painter.drawPolygon(QPolygonF(points))

    elif mood == "failure":
        phase = (elapsed % 2.6) - 1.2
        if 0 < phase < 0.55:
            painter.setBrush(QColor("#73cfff"))
            painter.setOpacity(1.0 - phase / 0.55)
            painter.drawEllipse(QPointF(0.77, 0.49 + 0.46 * phase), 0.017, 0.025)

    elif mood == "sleep":
        for i in range(2):
            phase = (elapsed / 1.8 + i * 0.48) % 1
            color = QColor("#8ed9ff")
            color.setAlphaF(0.75 * math.sin(math.pi * phase))
            painter.setPen(QPen(color, 0.013))
            painter.setBrush(Qt.NoBrush)
            radius = 0.017 + 0.018 * phase
            painter.drawEllipse(QPointF(0.74 + 0.14 * phase, 0.43 - 0.27 * phase), radius, radius)

    painter.restore()
