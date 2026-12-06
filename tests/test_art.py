from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QMenu

from octopet import pet
from octopet.animation import EFFECT_MOODS, REACTION_SECONDS, SETTLING_MOODS, paint_effect, pose, transition_frame
from octopet.art import FACE, FACES, FUR, SPRITES, ArtStore, match_palette
from octopet.config import Config


@pytest.fixture(scope="module")
def art(qt_app):
    return ArtStore()


def test_every_sheet_loads(art):
    poses = {pose for sheet in SPRITES["sheets"] for row in sheet["rows"] for pose in row}
    assert poses <= art.images.keys()
    assert FACES.keys() <= art.images.keys()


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


@pytest.mark.parametrize("sheet", SPRITES["sheets"])
def test_source_palettes_match_the_same_target(sheet):
    palette = sheet["palette"]
    sample = QImage(3, 1, QImage.Format_RGBA8888)
    sample.setPixelColor(0, 0, QColor(*palette["fur"]))
    sample.setPixelColor(1, 0, QColor(*palette["face"]))
    sample.setPixelColor(2, 0, QColor(250, 250, 250, 0))
    result = match_palette(sample, palette)
    assert result.pixelColor(0, 0).getRgb() == (*FUR, 255)
    assert result.pixelColor(1, 0).getRgb() == (*FACE, 255)
    assert result.pixelColor(2, 0).alpha() == 0


def test_blend_preserves_opaque_pixels_and_fades_the_new_silhouette(qt_app):
    previous = QImage(2, 1, QImage.Format_RGBA8888)
    previous.fill(Qt.transparent)
    previous.setPixelColor(0, 0, QColor("#ff0000"))
    target = QImage(2, 1, QImage.Format_RGBA8888)
    target.fill(QColor("#0000ff"))
    start, end = QPixmap.fromImage(previous), QPixmap.fromImage(target)
    mid = transition_frame(start, end, 0.5).toImage()
    assert mid.pixelColor(0, 0).alpha() >= 253
    assert 120 <= mid.pixelColor(0, 0).red() <= 135
    assert 120 <= mid.pixelColor(0, 0).blue() <= 135
    assert 120 <= mid.pixelColor(1, 0).alpha() <= 135
    assert transition_frame(start, end, 0.0) is start
    assert transition_frame(start, end, 1.0) is end


def test_pet_keeps_anchor_and_uses_intermediate_frames(art, monkeypatch):
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(pet, "time", SimpleNamespace(monotonic=lambda: clock.now))
    cfg = Config(pet_size=112)
    menu = QMenu()
    widget = pet.DesktopPet(art, cfg, menu)
    widget.show()
    try:
        original = widget.pixmap().toImage()
        geometry, anchor = widget.frameGeometry(), widget.anchor_geometry()
        widget.set_mood("approval")
        target = widget._frames[("approval", 0)].toImage()
        assert widget.pixmap().toImage() == original
        clock.now = 0.1
        widget._render_frame()
        assert widget.pixmap().toImage() not in (original, target)
        assert widget.frameGeometry() == geometry and widget.anchor_geometry() == anchor
        cfg.animate_pet = False
        widget.set_animation(False)
        assert widget.pixmap().toImage() == target
    finally:
        widget.close()
