"""Render the pet sprite into assets/octopet.ico (multi-size) for the Windows exe."""
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from octopet import sprites  # noqa: E402

app = QGuiApplication(sys.argv)
size = 256
img = QImage(size, size, QImage.Format_ARGB32)
img.fill(Qt.transparent)
px = 9
p = QPainter(img)
sprites.paint_pet(p, (size - sprites.GRID_W * px) / 2, (size - sprites.GRID_H * px) / 2, px, "open", 0, blush=True)
p.end()
out = Path(__file__).resolve().parents[1] / "assets" / "octopet.ico"
ok = img.save(str(out), "ICO")
print(out, ok)
