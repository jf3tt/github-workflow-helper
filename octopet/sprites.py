"""Pixel-art octocat-style pet, composed from small character grids.

Every sprite is a list of equal-length strings; each character maps to a
palette colour ('.' is transparent). Frames are composed at runtime:
body + eyes + tentacles, so we get many animation frames from few grids.
"""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QPainter

GRID_W = 26
GRID_H = 24

PALETTE = {
    "O": "#0d1117",  # outline
    "B": "#2b3137",  # body
    "b": "#3d454e",  # body highlight
    "F": "#f4cbb2",  # face
    "f": "#e3a98c",  # face shade
    "E": "#0d1117",  # eye
    "W": "#ffffff",  # eye shine
    "N": "#d2697a",  # nose
    "P": "#f29bb0",  # blush
    "T": "#5fb3f9",  # tear
}

# Head + body, rows 0..16. Eyes go on rows 8..10, nose on row 11.
BODY = [
    "....OO..............OO....",
    "....ObO............ObO....",
    "....ObBO..........OBbO....",
    "....OBBBOOOOOOOOOOBBBO....",
    "...OBBBBBBBBBBBBBBBBBBO...",
    "...ObBBBBBBBBBBBBBBBBBO...",
    "..OBBBFFFFFFFFFFFFFFBBBO..",
    "..OBBFFFFFFFFFFFFFFFFBBO..",
    "..OBFFFFFFFFFFFFFFFFFFBO..",
    "..OBFFFFFFFFFFFFFFFFFFBO..",
    "..OBFFFFFFFFFFFFFFFFFFBO..",
    "..OBFFFFFFFFFNFFFFFFFFBO..",
    "..OBBFfFFFFFFFFFFFFfFBBO..",
    "...OBBffFFFFFFFFFFffBBO...",
    "....OBBBBBBBBBBBBBBBBO....",
    ".....OBBBBBBBBBBBBBBO.....",
    "......OBBBBBBBBBBBBO......",
]
EYE_ROW = 8
LEFT_EYE_COL = 7
RIGHT_EYE_COL = 16

# 3x3 eye patches (placed at LEFT_EYE_COL / RIGHT_EYE_COL, row EYE_ROW).
# '.' keeps whatever is underneath.
EYES = {
    "open": ["WE.", "EE.", "EE."],
    "look_l": ["WE.", "EE.", "EE."],
    "look_r": [".WE", ".EE", ".EE"],
    "closed": ["...", "...", "EEE"],
    "happy": [".E.", "E.E", "..."],
    "sad": ["...", "EEE", ".E."],
    "x": ["E.E", ".E.", "E.E"],
}

# Tentacles, rows 17..23 (7 rows). Several wiggle frames.
TENTACLES = [
    [
        "......OBBOBBOBBOBBO.......",
        ".....OBBOOBBOBBOOBBO......",
        "....OBBO.OBBOBBO.OBBO.....",
        "...OBBO..OBBOBBO..OBBO....",
        "...OBO...OBO.OBO...OBO....",
        "...OO.....O...O.....OO....",
        "..........................",
    ],
    [
        "......OBBOBBOBBOBBO.......",
        ".....OBBOOBBOBBOOBBO......",
        "....OBBO.OBBOBBO.OBBO.....",
        "....OBBO.OBBOBBO.OBBO.....",
        "...OBBO..OBO.OBO..OBBO....",
        "...OO....OO...OO....OO....",
        "..........................",
    ],
    [
        "......OBBOBBOBBOBBO.......",
        ".....OBBOOBBOBBOOBBO......",
        ".....OBBO.OBBOBBO.OBBO....",
        "....OBBO..OBBO.OBBO.OBBO..",
        "....OBO...OBO..OBO..OBO...",
        ".....OO.....O...O....OO...",
        "..........................",
    ],
]

# Small overlay sprites (drawn above the head).
CLOUD = [
    "....OOOO.......",
    "..OOggggOOOO...",
    ".OggggggggggO..",
    "OgggggggggggggO",
    ".OOOOOOOOOOOOO.",
]
CLOUD_PAL = {"O": "#57606a", "g": "#8c959f"}

HEART = [
    ".RR.RR.",
    "RRRRRRR",
    "RRRRRRR",
    ".RRRRR.",
    "..RRR..",
    "...R...",
]
HEART_PAL = {"R": "#f85149"}

ZZZ = [
    "ZZZZ",
    "..Z.",
    ".Z..",
    "ZZZZ",
]
ZZZ_PAL = {"Z": "#8b949e"}


def _paint_grid(p: QPainter, grid, palette, x0: float, y0: float, px: float):
    for gy, row in enumerate(grid):
        for gx, ch in enumerate(row):
            if ch == ".":
                continue
            color = palette.get(ch)
            if color is None:
                continue
            p.fillRect(
                QRect(round(x0 + gx * px), round(y0 + gy * px), round(px), round(px)),
                QColor(color),
            )


def compose(eyes: str, tentacle_frame: int, blush: bool = False):
    """Return a full GRID_W x GRID_H grid for the given pose."""
    grid = [list(r) for r in BODY] + [list(r) for r in TENTACLES[tentacle_frame % len(TENTACLES)]]
    patch = EYES[eyes]
    for col in (LEFT_EYE_COL, RIGHT_EYE_COL):
        for dy, prow in enumerate(patch):
            for dx, ch in enumerate(prow):
                if ch != ".":
                    grid[EYE_ROW + dy][col + dx] = ch
    if blush:
        for col in (LEFT_EYE_COL - 2, RIGHT_EYE_COL + 3):
            grid[EYE_ROW + 3][col] = "P"
            grid[EYE_ROW + 3][col + 1] = "P"
    return ["".join(r) for r in grid]


def paint_pet(p: QPainter, x0, y0, px, eyes="open", tentacle_frame=0, blush=False, tint=None):
    pal = PALETTE
    if tint:
        pal = dict(PALETTE)
        pal["B"] = tint[0]
        pal["b"] = tint[1]
    _paint_grid(p, compose(eyes, tentacle_frame, blush), pal, x0, y0, px)


def paint_tear(p: QPainter, x0, y0, px, phase: float):
    """A falling tear under the left eye; phase in [0,1)."""
    gx = LEFT_EYE_COL
    gy = EYE_ROW + 3 + phase * 4
    p.fillRect(QRect(round(x0 + gx * px), round(y0 + gy * px), round(px), round(px * 1.5)), QColor(PALETTE["T"]))


def paint_cloud(p, x0, y0, px, raining_phase: int):
    _paint_grid(p, CLOUD, CLOUD_PAL, x0, y0, px)
    drop = QColor("#5fb3f9")
    for i, gx in enumerate((3, 7, 11)):
        gy = 5 + ((raining_phase + i * 2) % 4)
        p.fillRect(QRect(round(x0 + gx * px), round(y0 + gy * px), round(px), round(px)), drop)


def paint_heart(p, x0, y0, px):
    _paint_grid(p, HEART, HEART_PAL, x0, y0, px)


def paint_zzz(p, x0, y0, px):
    _paint_grid(p, ZZZ, ZZZ_PAL, x0, y0, px)
