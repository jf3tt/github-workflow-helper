import pytest
from PySide6.QtGui import QColor, QGuiApplication, QPalette

from octopet import pet, ui


def test_poller_preserves_identity_until_new_token_is_verified(qt_app, monkeypatch):
    poller = pet.Poller(pet.Config())
    monkeypatch.setattr(pet.GitHubClient, "login", lambda self: "octocat")
    poller._sync_client("old-token")

    def offline(self):
        raise pet.GitHubError("Network unavailable")

    monkeypatch.setattr(pet.GitHubClient, "login", offline)
    with pytest.raises(pet.GitHubError, match="Network unavailable"):
        poller._sync_client("new-token")
    assert poller._login == "octocat"
    assert poller._client.token == "old-token"

    monkeypatch.setattr(pet.GitHubClient, "login", lambda self: "octocat")
    poller._sync_client("new-token")
    assert poller._login == "octocat"
    assert poller._client.token == "new-token"


def luminance(color: str) -> float:
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    c = QColor(color)
    return 0.2126 * channel(c.redF()) + 0.7152 * channel(c.greenF()) + 0.0722 * channel(c.blueF())


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# Windows accent colors: default blue, a pale yellow, a dark purple, and a mid green.
ACCENTS = ("#0067c0", "#ffd700", "#4a148c", "#2e8b57")


@pytest.fixture(params=[(dark, accent) for dark in (True, False) for accent in ACCENTS],
                ids=lambda value: f"{'dark' if value[0] else 'light'}-{value[1]}")
def theme(request, qt_app, monkeypatch):
    dark, accent = request.param
    monkeypatch.setattr(ui, "dark_mode", lambda: dark)
    palette = QGuiApplication.palette()
    role = QPalette.Accent if hasattr(QPalette, "Accent") else QPalette.Highlight
    palette.setColor(role, QColor(accent))
    monkeypatch.setattr(QGuiApplication, "palette", staticmethod(lambda: palette))
    return dark


def test_text_is_readable(theme):
    background, surface, text, muted, _, accent, selection = ui.colors()
    for base in (background, surface, selection):
        assert contrast(text, base) >= 4.5  # selection: hovered buttons and list rows
    for base in (background, surface):
        assert contrast(muted, base) >= 4.5


def test_controls_and_focus_are_visible(theme):
    background, surface, _, muted, _, accent, _ = ui.colors()
    for base in (background, surface):
        assert contrast(accent, base) >= 3  # focus rings and checked boxes
        assert contrast(muted, base) >= 3  # unchecked box outlines
    assert contrast(ui.on_accent(), accent) >= 4.5  # text on the primary button


def test_card_status_colors_are_readable(theme):
    _, surface, *_ = ui.colors()
    for dark_color, light_color in pet.CARD_COLORS.values():
        assert contrast(dark_color if theme else light_color, surface) >= 4.5


def test_fluent_strokes_and_focus_are_visible(theme):
    f = ui.fluent()
    for base in (f["background"], f["card"], f["control"]):
        assert contrast(f["strong_stroke"], base) >= 3  # toggle switch outline and knob when off
        assert contrast(f["focus"], base) >= 3  # keyboard focus ring
    assert contrast(f["secondary"], f["card"]) >= 4.5  # card descriptions


def test_toggle_switch_and_settings_card(theme, qt_app):
    switch = ui.ToggleSwitch()
    assert switch.isCheckable() and not switch.isChecked()
    assert switch.sizeHint().height() >= 32
    card = ui.SettingsCard("Animation", "Play the piano", switch)
    assert card.minimumHeight() >= 68
    assert switch.accessibleName() == "Animation"
    card.set_description("")
    assert card.description.isHidden()
