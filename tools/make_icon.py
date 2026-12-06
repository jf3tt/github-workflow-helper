"""Render the Classic Octocat into the Windows executable icon."""
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from octopet.art import ArtStore  # noqa: E402

app = QGuiApplication(sys.argv)
image = ArtStore().scaled("idle", 0, 256)
if image is None or not image.save(str(root / "assets" / "octopet.ico"), "ICO"):
    raise SystemExit("Could not save the Classic Octocat icon")
