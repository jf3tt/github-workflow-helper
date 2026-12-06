import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from octopet import ui


@pytest.fixture(autouse=True)
def app(qt_app):
    return qt_app


def test_clicking_a_row_toggles_its_switch():
    switch = ui.Switch()
    group = ui.SettingsGroup("Desktop pet")
    row = group.add_row("Animation", "Play the piano.", switch)
    group.resize(400, 200)
    group.show()
    QTest.mouseClick(row, Qt.LeftButton, pos=QPoint(10, row.height() // 2))
    assert switch.isChecked()
    assert switch.accessibleName() == "Animation"
    assert switch.accessibleDescription() == "Play the piano."


def test_disabled_switch_ignores_row_clicks():
    switch = ui.Switch()
    switch.setEnabled(False)
    group = ui.SettingsGroup("Desktop pet")
    row = group.add_row("Show on desktop", "", switch)
    QTest.mouseClick(row, Qt.LeftButton)
    assert not switch.isChecked()


def test_row_detail_can_change_and_hide():
    group = ui.SettingsGroup("GitHub")
    row = group.add_row("Account", "Signed in", QPushButton("Sign out"))
    row.set_detail("")
    assert row.detail.isHidden()
    row.set_detail("Signed in as @octo")
    assert not row.detail.isHidden() and row.control.accessibleDescription() == "Signed in as @octo"
