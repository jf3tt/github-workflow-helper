"""Shared colors and styling for Octopet windows."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QLabel,
    QStyle,
    QStyleOptionButton,
    QToolButton,
)


def dark_mode() -> bool:
    return QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light


def _luminance(color: QColor) -> float:
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(color.redF()) + 0.7152 * channel(color.greenF()) + 0.0722 * channel(color.blueF())


def contrast(first: QColor, second: QColor) -> float:
    """WCAG contrast ratio between two colors."""
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def accent_color() -> QColor:
    """The user's Windows accent color, adjusted to stand out (3:1) on this theme."""
    palette = QGuiApplication.palette()
    color = palette.color(QPalette.Accent) if hasattr(QPalette, "Accent") else palette.color(QPalette.Highlight)
    if not color.isValid():
        color = QColor("#0067c0")
    dark = dark_mode()
    backgrounds = [QColor(c) for c in (("#202020", "#2b2b2b") if dark else ("#f3f3f3", "#ffffff"))]
    hue, saturation, lightness = color.hslHueF(), color.hslSaturationF(), color.lightnessF()
    hue = max(hue, 0.0)
    # Lighten on dark backgrounds and darken on light ones until the accent reads as a control color.
    step = 0.02 if dark else -0.02
    while min(contrast(color, base) for base in backgrounds) < 3.2 and 0.0 < lightness < 1.0:
        lightness = min(1.0, max(0.0, lightness + step))
        color = QColor.fromHslF(hue, saturation, lightness)
    return color


def colors() -> tuple[str, str, str, str, str, str, str]:
    """Background, surface, text, secondary text, border, accent and selection colors.

    Neutral grays close to Windows 11, with the system accent for focus and
    selected states.
    """
    accent = accent_color()
    if dark_mode():
        background, surface, text, muted, edge = "#202020", "#2b2b2b", "#f3f3f3", "#b3b3b3", "#454545"
    else:
        background, surface, text, muted, edge = "#f3f3f3", "#ffffff", "#1b1b1b", "#5c5c5c", "#c8c8c8"
    selection = QColor(accent)
    base = QColor(surface)
    mix = 0.16
    selection = QColor.fromRgbF(
        base.redF() + (selection.redF() - base.redF()) * mix,
        base.greenF() + (selection.greenF() - base.greenF()) * mix,
        base.blueF() + (selection.blueF() - base.blueF()) * mix,
    )
    return background, surface, text, muted, edge, accent.name(), selection.name()


def on_accent() -> str:
    """Text color that stays readable on the accent color."""
    accent = accent_color()
    return "#000000" if contrast(accent, QColor("#000000")) >= contrast(accent, QColor("#ffffff")) else "#ffffff"


def window_style() -> str:
    background, card, text, muted, edge, accent, selection = colors()
    accent_text = on_accent()
    return f"""
    QDialog {{ background: {background}; color: {text}; }}
    QLabel, QCheckBox {{ color: {text}; font-size: 13px; }}
    QLabel#pageTitle {{ font-size: 20px; font-weight: 600; }}
    QLabel#sectionTitle {{ font-size: 14px; font-weight: 600; }}
    QLabel#secondaryText {{ color: {muted}; }}
    QScrollArea#settingsScroll, QWidget#settingsBody {{ background: transparent; border: none; }}
    QFrame#divider {{ background: {edge}; border: none; max-height: 1px; min-height: 1px; }}
    QPushButton, QToolButton, QLineEdit, QComboBox {{
        background: {card}; color: {text}; border: 1px solid {edge};
        border-radius: 4px; min-height: 26px; padding: 1px 12px; font-size: 13px;
    }}
    QComboBox {{ padding-right: 26px; }}
    QComboBox::drop-down {{ width: 24px; subcontrol-origin: padding; border: none; }}
    QComboBox::down-arrow {{ image: none; }}
    QComboBox QAbstractItemView, QListWidget, QMenu {{
        background: {card}; color: {text}; selection-background-color: {selection};
        selection-color: {text}; border: 1px solid {edge}; border-radius: 4px;
        outline: none;
    }}
    QListWidget::item, QAbstractItemView::item {{ min-height: 26px; padding: 2px 6px; }}
    QLineEdit {{ selection-background-color: {selection}; selection-color: {text}; }}
    QPushButton:hover, QComboBox:hover {{ background: {selection}; }}
    QPushButton:pressed {{ background: {background}; }}
    QPushButton#primaryButton {{ background: {accent}; color: {accent_text}; border-color: {accent}; }}
    QPushButton#primaryButton:hover {{ background: {accent}; border-color: {text}; }}
    QPushButton:focus, QToolButton:focus, QComboBox:focus, QLineEdit:focus, QListWidget:focus {{
        border: 2px solid {accent}; padding: 0 11px;
    }}
    QComboBox:focus {{ padding-right: 25px; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; image: none; }}
    QCheckBox {{ min-height: 26px; spacing: 8px; padding: 0 4px; border: 2px solid transparent;
                 margin-left: -6px; }}
    QCheckBox:focus {{ border: 2px solid {accent}; border-radius: 4px; }}
    QPushButton:disabled, QCheckBox:disabled, QComboBox:disabled,
    QLineEdit:disabled, QListWidget:disabled {{ color: {muted}; background: {background}; }}
    QScrollBar:vertical {{ width: 9px; background: transparent; margin: 2px 0; }}
    QScrollBar::handle:vertical {{ background: {edge}; border-radius: 4px; min-height: 28px; }}
    QScrollBar::handle:vertical:hover {{ background: {muted}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QMenu {{ padding: 4px; }}
    QMenu::item {{ padding: 6px 24px 6px 12px; margin: 1px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {selection}; }}
    QMenu::separator {{ height: 1px; background: {edge}; margin: 4px 7px; }}
    """


class Dropdown(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        _, _, text, muted, _, _, _ = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(text if self.isEnabled() else muted), 1.7,
                            Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x = self.width() - 15 if self.layoutDirection() == Qt.LeftToRight else 15
        y = self.height() / 2
        painter.drawPolyline(QPolygonF([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)]))
        painter.end()


class CheckBox(QCheckBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        indicator = self.style().subElementRect(QStyle.SE_CheckBoxIndicator, option, self)
        if not indicator.isValid():
            return
        background, card, _, muted, edge, accent, _ = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        checked = self.isChecked()
        # Unchecked boxes use the secondary text color so their outline stays visible (3:1).
        stroke = accent if checked and self.isEnabled() else muted if self.isEnabled() else edge
        fill = accent if checked and self.isEnabled() else card
        painter.setPen(QPen(QColor(stroke), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(indicator.adjusted(0, 0, -1, -1), 3, 3)
        if checked:
            x = indicator.x()
            y = indicator.y()
            width = indicator.width()
            height = indicator.height()
            painter.setPen(QPen(QColor(on_accent() if self.isEnabled() else muted), 1.7,
                                Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolyline(QPolygonF([QPointF(x + width * 0.24, y + height * 0.50),
                                            QPointF(x + width * 0.43, y + height * 0.68),
                                            QPointF(x + width * 0.75, y + height * 0.30)]))
        painter.end()


class CloseButton(QToolButton):
    """A dismiss button whose cross is drawn at the exact center, unlike a font glyph."""

    SIZE = 24

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.PointingHandCursor)
        # Ignore inherited button styles (such as a minimum height); paintEvent draws everything.
        self.setStyleSheet("QToolButton { min-height: 0; min-width: 0; padding: 0; border: none; }")

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        _, _, text, _, _, accent, selection = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.hasFocus():
            painter.setPen(QPen(QColor(accent), 2))
        else:
            painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(selection) if self.underMouse() or self.isDown() else Qt.NoBrush)
        painter.drawRoundedRect(box, 6, 6)
        painter.setPen(QPen(QColor(text), 1.6, Qt.SolidLine, Qt.RoundCap))
        center = box.center()
        arm = 4.5
        painter.drawLine(center + QPointF(-arm, -arm), center + QPointF(arm, arm))
        painter.drawLine(center + QPointF(-arm, arm), center + QPointF(arm, -arm))
        painter.end()


def heading(text: str, role: str = "pageTitle") -> QLabel:
    label = QLabel(text)
    label.setObjectName(role)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    return label


def toast_position(area: QRect, size: QSize, pet: QRect | None = None) -> QPoint:
    gap = 8
    if pet is None:
        return QPoint(max(area.left(), area.right() + 1 - size.width() - 12),
                      max(area.top(), area.bottom() + 1 - size.height() - 12))

    x = pet.x() + (pet.width() - size.width()) // 2
    top = pet.top() - size.height() - gap
    below = pet.bottom() + 1 + gap
    if top < area.top() and below + size.height() <= area.bottom() + 1:
        top = below
    return QPoint(
        max(area.left(), min(x, area.right() + 1 - size.width())),
        max(area.top(), min(top, area.bottom() + 1 - size.height())),
    )
