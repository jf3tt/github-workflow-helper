"""Render the Classic Octocat into the multi-size Windows executable icon."""
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QGuiApplication

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from octopet.art import ArtStore  # noqa: E402

# Windows picks the closest size for the taskbar, Explorer and title bars.
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def png_bytes(image) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise SystemExit("Could not encode an icon image")
    return bytes(data)


app = QGuiApplication(sys.argv)
art = ArtStore()
images = []
for size in SIZES:
    image = art.scaled("idle", 0, size)
    if image is None:
        raise SystemExit("Could not load the Classic Octocat sprites")
    images.append((size, png_bytes(image)))

# ICO: a header, one directory entry per image, then the PNG-compressed images.
header = struct.pack("<HHH", 0, 1, len(images))
offset = len(header) + 16 * len(images)
entries, blobs = [], []
for size, blob in images:
    dimension = 0 if size >= 256 else size  # 0 means 256 in the ICO format
    entries.append(struct.pack("<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(blob), offset))
    blobs.append(blob)
    offset += len(blob)
output = root / "assets" / "octopet.ico"
output.write_bytes(header + b"".join(entries) + b"".join(blobs))
print(output, ", ".join(f"{size}px" for size in SIZES))
