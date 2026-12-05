"""Read the fixed-size animation frames from the bundled sprite sheet."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QImage

SPRITE_SHEET = Path(__file__).resolve().parent / "assets" / "octocat-sprites.png"
FRAME_SIZE = 144
FRAMES = {
    "auth": ((0, 0), (1, 0), 3.8, 0.16),
    "sleep": ((2, 0), (3, 0), 1.1, 0.9),
    "idle": ((0, 1), (1, 1), 3.3, 0.16),
    "running": ((2, 1), (3, 1), 0.65, 0.65),
    "success": ((0, 2), (1, 2), 0.85, 0.45),
    "failure": ((2, 2), (3, 2), 0.9, 0.7),
}


class ArtStore:
    def __init__(self):
        self.images: dict[tuple[str, int], QImage] = {}
        sheet = QImage(str(SPRITE_SHEET))
        if sheet.width() == 4 * FRAME_SIZE and sheet.height() == 3 * FRAME_SIZE:
            for mood, (first, second, _, _) in FRAMES.items():
                for frame, (column, row) in enumerate((first, second)):
                    self.images[mood, frame] = sheet.copy(
                        column * FRAME_SIZE, row * FRAME_SIZE, FRAME_SIZE, FRAME_SIZE
                    )

    def frame(self, mood: str, elapsed: float) -> int:
        _, _, first_duration, second_duration = FRAMES[mood]
        return int(elapsed % (first_duration + second_duration) >= first_duration)

    def get(self, mood: str, frame: int) -> QImage | None:
        return self.images.get((mood, frame))
