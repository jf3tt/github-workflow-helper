import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter

from octopet.animation import EFFECT_MOODS, REACTION_SECONDS, SETTLING_MOODS, paint_effect, pose
from octopet.art import FACES, SPRITES, ArtStore


@pytest.fixture(scope="module")
def art():
    QGuiApplication.instance() or QGuiApplication([])
    return ArtStore()


def test_every_sheet_loads(art):
    poses = {pose for sheet in SPRITES["sheets"] for row in sheet["rows"] for pose in row}
    assert poses <= art.images.keys()
    assert FACES.keys() <= art.images.keys()


MOODS = ("auth", "sleep", "idle", "waiting", "approval", "piano", "ensemble", "success", "failure", "cancelled")


@pytest.mark.parametrize("mood", MOODS)
def test_every_mood_has_a_drawn_pose(art, mood):
    for step in range(0, 400):
        name, frame = pose(mood, step * 0.05)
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
