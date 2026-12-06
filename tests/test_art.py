from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QEnterEvent, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QMenu

from octopet import pet
from octopet.animation import EFFECT_MOODS, REACTION_SECONDS, SETTLING_MOODS, catch_direction, paint_effect, pose
from octopet.art import REFERENCE_SIZE, SPRITES, ArtStore
from octopet.config import Config


@pytest.fixture(scope="module")
def art(qt_app):
    return ArtStore()


def test_every_sheet_loads(art):
    poses = {pose for sheet in SPRITES["sheets"] for row in sheet["rows"] for pose in row}
    assert poses <= art.images.keys()


MOODS = ("auth", "sleep", "idle", "waiting", "approval", "piano", "ensemble", "success", "failure", "cancelled")


@pytest.mark.parametrize("mood", MOODS)
def test_every_mood_has_a_drawn_pose(art, mood):
    expected = {pose(mood, step * 0.05) for step in range(400)}
    for name, frame in expected:
        assert name in art.images, (mood, name)
        image = art.desktop_frame(name, frame, 80)
        assert image is not None and image.size().width() == 80


@pytest.mark.parametrize("reaction", sorted(REACTION_SECONDS))
def test_every_reaction_has_a_drawn_pose(art, reaction):
    for step in range(0, int(REACTION_SECONDS[reaction] * 20)):
        name, _ = pose("idle", step * 0.05, reaction)
        assert name in art.images


def test_results_settle_into_idle_gestures():
    for mood in SETTLING_MOODS:
        assert pose(mood, 100.0)[0] in ("idle", "glance", "stretch", "ear")


def test_still_pet_uses_the_first_frame():
    assert pose("piano", 0.0) == ("piano", 0)
    assert pose("cancelled", 0.0) == ("sleep", 0)


def test_cancelled_card_icon_uses_the_sleep_pose(art):
    assert art.scaled("cancelled", 0, 36) == art.scaled("sleep", 0, 36)


@pytest.mark.parametrize("mood", EFFECT_MOODS)
def test_effects_paint(art, mood):
    image = QImage(80, 80, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    paint_effect(painter, mood, 0.6, 80)
    painter.end()


def test_pet_keeps_anchor_and_uses_intermediate_frames(art, monkeypatch):
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(pet, "time", SimpleNamespace(monotonic=lambda: clock.now))
    cfg = Config(pet_size=112)
    menu = QMenu()
    widget = pet.DesktopPet(art, cfg, menu)
    widget.show()
    try:
        widget._hover_started = None
        widget._render_frame()
        geometry, anchor = widget.frameGeometry(), widget.anchor_geometry()
        widget.set_mood("approval")
        anticipation = QPixmap.fromImage(art.desktop_frame("anticipation", 0, 112))
        assert widget.pixmap().toImage() == anticipation.toImage()
        clock.now = 0.1
        widget._render_frame()
        keys = QPixmap.fromImage(art.desktop_frame("keys", 0, 112))
        assert widget.pixmap().toImage() == keys.toImage()
        assert widget.frameGeometry() == geometry and widget.anchor_geometry() == anchor
        cfg.animate_pet = False
        widget.set_animation(False)
        target = QPixmap.fromImage(art.desktop_frame("approval", 0, 112))
        assert widget.pixmap().toImage() == target.toImage()
    finally:
        widget.close()


@pytest.mark.parametrize(("dx", "dy", "direction"), [
    (0, -1, "up"), (1, -1, "up_right"), (1, 0, "right"), (1, 1, "down_right"),
    (0, 1, "down"), (-1, 1, "down_left"), (-1, 0, "left"), (-1, -1, "up_left"),
])
def test_cursor_directions_have_complete_animation(art, dx, dy, direction):
    assert catch_direction(dx, dy) == direction
    frames = art.images[f"catch_{direction}"]
    assert len(frames) == 4
    assert frames[0] != frames[1] != frames[2] != frames[3]


def test_cat_reaches_toward_cursor_and_resumes_mood_on_leave(art, monkeypatch):
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(pet, "time", SimpleNamespace(monotonic=lambda: clock.now))
    widget = pet.DesktopPet(art, Config(pet_size=112), QMenu())
    point = QPointF(20, 40)
    widget.enterEvent(QEnterEvent(point, point, point))
    assert widget._displayed == ("catch_left", 0)
    clock.now = 0.15
    widget._render_frame()
    assert widget._displayed == ("catch_left", 1)
    widget._track_cursor(90, 80)
    clock.now = 0.5
    widget._render_frame()
    assert widget._displayed == ("catch_down_right", 0)
    widget.leaveEvent(pet.QEvent(pet.QEvent.Leave))
    assert widget._displayed == ("idle", 0)
    assert widget._inbetweens == (("catch_down_right", 3),)
    clock.now = 0.6
    widget._render_frame()
    assert not widget._inbetweens


def test_sprite_frames_keep_a_transparent_canvas(art):
    for name, frames in art.images.items():
        for frame in range(len(frames)):
            image = art.desktop_frame(name, frame, REFERENCE_SIZE)
            assert image.size().toTuple() == (REFERENCE_SIZE, REFERENCE_SIZE)
            assert image.pixelColor(0, 0).alpha() == 0
            assert image.pixelColor(REFERENCE_SIZE - 1, REFERENCE_SIZE - 1).alpha() == 0


def test_piano_alternates_paw_positions_with_a_stable_instrument(art):
    frames = [art.desktop_frame("piano", frame, REFERENCE_SIZE) for frame in range(4)]
    paws = QRect(133, 147, 74, 64)
    assert all(frames[i].copy(paws) != frames[(i + 1) % 4].copy(paws) for i in range(4))
    assert all(frame.pixelColor(260, 170).alpha() >= 250 for frame in frames)
