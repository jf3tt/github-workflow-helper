"""Read the fixed-size animation frames from the bundled sprite sheet."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

ASSETS = Path(__file__).resolve().parent / "assets"
DEFAULT_SKIN = "pixel"
SKINS = {
    "pixel": ("Pixel Octocat", "octocat-sprites.png", Qt.FastTransformation),
    "classic": ("Classic Octocat", "classic-octocat-sprites.png", Qt.SmoothTransformation),
    "gopher": ("Go Gopher", "go-gopher-sprites.png", Qt.SmoothTransformation),
}
PIANO_SHEETS = {
    "pixel": "pixel-piano-sprites.png",
    "classic": "classic-piano-sprites.png",
}
PIANO_FRAMES = 4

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
        self.images: dict[tuple[str, str, int], QImage] = {}
        for skin, (_, filename, _) in SKINS.items():
            sheet = QImage(str(ASSETS / filename))
            frame_size = sheet.width() // 4
            if not frame_size or sheet.width() != 4 * frame_size or sheet.height() != 3 * frame_size:
                continue
            for mood, (first, second, _, _) in FRAMES.items():
                for frame, (column, row) in enumerate((first, second)):
                    self.images[skin, mood, frame] = sheet.copy(
                        column * frame_size, row * frame_size, frame_size, frame_size
                    )

        for skin, filename in PIANO_SHEETS.items():
            sheet = QImage(str(ASSETS / filename))
            size = sheet.width() // 2
            if size and sheet.width() == sheet.height() == 2 * size:
                for frame in range(PIANO_FRAMES):
                    self.images[skin, "piano", frame] = sheet.copy(
                        frame % 2 * size, frame // 2 * size, size, size
                    )

    def has_piano(self, skin: str) -> bool:
        return (skin, "piano", 0) in self.images

    def available(self, skin: str) -> bool:
        return (skin, "idle", 0) in self.images

    def frame(self, mood: str, elapsed: float) -> int:
        _, _, first_duration, second_duration = FRAMES[mood]
        return int(elapsed % (first_duration + second_duration) >= first_duration)

    def scaled(self, skin: str, mood: str, frame: int, size: int) -> QImage | None:
        if not self.available(skin):
            skin = DEFAULT_SKIN
        image = self.images.get((skin, mood, frame))
        if image is None:
            return None
        return image.scaled(size, size, Qt.KeepAspectRatio, SKINS[skin][2])
