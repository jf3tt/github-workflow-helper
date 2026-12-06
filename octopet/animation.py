"""Sprite timing and small effects that leave the pet anchored."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF

from .art import EFFECTS

CELEBRATION_SECONDS = 2.25
IDLE_AFTER_SECONDS = 6.0
REACTION_SECONDS = {"finale": 2.5, "wrong_note": 0.85}
EFFECT_MOODS = ("piano", "ensemble", "chord", "success", "failure", "sleep")
# Results the pet shows for a while before going back to idle gestures.
SETTLING_MOODS = ("success", "failure", "cancelled")


INBETWEEN_SECONDS = 0.085
CATCH_FRAME_SECONDS = 0.12
PIANO_POSES = {"piano", "waiting", "approval", "ensemble", "wrong_note", "chord", "bow"}
BODY_INBETWEENS = {
    "sleep": ("doze", 0),
    "failure": ("concern", 0),
    "stretch": ("reach", 0),
    "ear": ("paw_up", 0),
}


CATCH_DIRECTIONS = ("right", "down_right", "down", "down_left", "left", "up_left", "up", "up_right")


def catch_direction(dx: float, dy: float) -> str:
    if math.hypot(dx, dy) <= 0.08:
        return "down"
    sector = math.floor(math.atan2(dy, dx) / (math.pi / 4) + 0.5)
    return CATCH_DIRECTIONS[sector % len(CATCH_DIRECTIONS)]


def inbetweens(previous: str, target: str) -> tuple[tuple[str, int], ...]:
    if target.startswith("catch_"):
        return ()
    if previous in PIANO_POSES:
        if target in PIANO_POSES:
            return (("keys", 2),) if target == "bow" else ()
        return (("keys", 2), ("paw_up", 0))
    if target in PIANO_POSES:
        return (("anticipation", 0), ("keys", 0), ("keys", 1))
    if previous.startswith("catch_"):
        return ((previous, 3),)
    if target in BODY_INBETWEENS:
        return (BODY_INBETWEENS[target],)
    if previous in BODY_INBETWEENS:
        return (BODY_INBETWEENS[previous],)
    return ()


def pose(mood: str, elapsed: float, reaction: str = "") -> tuple[str, int]:
    if reaction == "finale":
        if elapsed < 0.85:
            return "chord", int(elapsed >= 0.38)
        return "bow", int(elapsed >= 1.75)
    if reaction:
        return reaction, int(elapsed * 5) % 2
    if mood in SETTLING_MOODS and elapsed >= IDLE_AFTER_SECONDS:
        return pose("idle", elapsed - IDLE_AFTER_SECONDS)
    if mood == "idle":
        phase = elapsed % 18
        if 2.5 <= phase < 3.15:
            return "glance", 0
        if 4.5 <= phase < 5.15:
            return "glance", 1
        if 8.0 <= phase < 9.1:
            return "stretch", 0
        if 13.0 <= phase < 13.8:
            return "ear", 0
        return "idle", int(6.65 <= phase < 6.85 or 16.6 <= phase < 16.8)
    if mood == "piano":
        return mood, int(elapsed * 5) % 4
    if mood == "ensemble":
        return mood, int(elapsed * 5) % 2
    if mood == "cancelled":
        return "sleep", 0
    if mood in ("waiting", "approval", "sleep", "success", "failure"):
        return mood, int(elapsed * (3 if mood == "waiting" else 1.3)) % 2
    return mood, int(elapsed % 4 >= 3.8)


def paint_effect(painter: QPainter, mood: str, elapsed: float, size: int):
    if mood not in EFFECT_MOODS or (mood == "success" and elapsed >= CELEBRATION_SECONDS):
        return
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size, size)
    painter.setPen(Qt.NoPen)

    if mood in ("piano", "ensemble", "chord"):
        for i in range(3 if mood == "ensemble" else 2):
            phase = (elapsed / 1.35 + i * 0.5) % 1
            color = QColor(("#a4aaff", "#e3b341", "#76dad0")[i])
            color.setAlphaF(0.92 * math.sin(math.pi * phase))
            notes = EFFECTS["notes"]
            x = notes["x"] + i * notes["spacing"] + 0.07 * phase
            y = notes["y"] - phase * 0.25
            painter.setBrush(color)
            painter.drawEllipse(QPointF(x, y), 0.023, 0.016)
            painter.setPen(QPen(color, 0.014, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPointF(x + 0.018, y), QPointF(x + 0.018, y - 0.075))
            painter.drawLine(QPointF(x + 0.018, y - 0.075), QPointF(x + 0.051, y - 0.057))
            painter.setPen(Qt.NoPen)

    elif mood == "success":
        for i, (x, y) in enumerate(EFFECTS["sparkles"]):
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
            x, y = EFFECTS["tear"]
            painter.drawEllipse(QPointF(x, y + 0.46 * phase), 0.017, 0.025)

    elif mood == "sleep":
        for i in range(2):
            phase = (elapsed / 1.8 + i * 0.48) % 1
            color = QColor("#8ed9ff")
            color.setAlphaF(0.75 * math.sin(math.pi * phase))
            painter.setPen(QPen(color, 0.013))
            painter.setBrush(Qt.NoBrush)
            radius = 0.017 + 0.018 * phase
            x, y = EFFECTS["bubbles"]
            painter.drawEllipse(QPointF(x + 0.14 * phase, y - 0.27 * phase), radius, radius)

    painter.restore()
