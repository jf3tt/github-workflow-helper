"""Shared colors and styling for Octopet windows."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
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


# Windows 11 (WinUI) theme colors, composited over the window background so Qt can
# use them as opaque values. Source: microsoft-ui-xaml Common_themeresources_any.xaml.
FLUENT = {
    True: {  # dark
        "background": "#202020",      # SolidBackgroundFillColorBase
        "card": "#2b2b2b",            # CardBackgroundFillColorDefault
        "card_stroke": "#1c1c1c",     # CardStrokeColorDefault
        "text": "#ffffff",            # TextFillColorPrimary
        "secondary": "#cfcfcf",       # TextFillColorSecondary
        "disabled": "#787878",        # TextFillColorDisabled
        "control": "#373737",         # ControlFillColorDefault
        "control_hover": "#3c3c3c",   # ControlFillColorSecondary
        "control_pressed": "#323232", # ControlFillColorTertiary
        "control_stroke": "#3a3a3a",  # ControlStrokeColorDefault
        "control_stroke_bottom": "#303030",  # ControlStrokeColorSecondary toward the bottom edge
        "strong_stroke": "#9f9f9f",   # ControlStrongStrokeColorDefault
        "focus": "#ffffff",           # FocusStrokeColorOuter
    },
    False: {  # light
        "background": "#f3f3f3",
        "card": "#fbfbfb",
        "card_stroke": "#e5e5e5",
        "text": "#1b1b1b",
        "secondary": "#5f5f5f",
        "disabled": "#a0a0a0",
        "control": "#fefefe",
        "control_hover": "#f9f9f9",
        "control_pressed": "#f5f5f5",
        "control_stroke": "#e5e5e5",
        "control_stroke_bottom": "#cccccc",
        "strong_stroke": "#8a8a8a",
        "focus": "#1b1b1b",
    },
}
FONT_FAMILY = "'Segoe UI Variable Text', 'Segoe UI', sans-serif"


def fluent() -> dict[str, str]:
    return FLUENT[dark_mode()]


def colors() -> tuple[str, str, str, str, str, str, str]:
    """Background, card, text, secondary text, card border, accent and hover colors."""
    f = fluent()
    return (f["background"], f["card"], f["text"], f["secondary"], f["card_stroke"],
            accent_color().name(), f["control_hover"])


def on_accent() -> str:
    """Text color that stays readable on the accent color (TextOnAccentFillColorPrimary)."""
    accent = accent_color()
    return "#000000" if contrast(accent, QColor("#000000")) >= contrast(accent, QColor("#ffffff")) else "#ffffff"


def window_style() -> str:
    f = fluent()
    accent = accent_color().name()
    accent_text = on_accent()
    return f"""
    QDialog {{ background: {f['background']}; color: {f['text']}; }}
    QWidget {{ font-family: {FONT_FAMILY}; }}
    QLabel, QCheckBox {{ color: {f['text']}; font-size: 14px; }}
    QLabel:disabled, QCheckBox:disabled {{ color: {f['disabled']}; }}
    QLabel#pageTitle {{ font-size: 28px; font-weight: 600; }}
    QLabel#dialogTitle {{ font-size: 20px; font-weight: 600; }}
    QLabel#sectionHeader {{ font-size: 14px; font-weight: 600; }}
    QLabel#secondaryText, QLabel#cardDescription {{ color: {f['secondary']}; font-size: 12px; }}
    QLabel#cardDescription:disabled {{ color: {f['disabled']}; }}
    QFrame#settingsCard {{
        background: {f['card']}; border: 1px solid {f['card_stroke']}; border-radius: 4px;
    }}
    QScrollArea#settingsScroll, QWidget#settingsBody {{ background: transparent; border: none; }}
    QPushButton, QToolButton, QLineEdit, QComboBox {{
        background: {f['control']}; color: {f['text']}; font-size: 14px;
        border: 1px solid {f['control_stroke']}; border-bottom-color: {f['control_stroke_bottom']};
        border-radius: 4px; min-height: 30px; padding: 0 11px;
    }}
    QPushButton:hover, QComboBox:hover {{ background: {f['control_hover']}; }}
    QPushButton:pressed {{ background: {f['control_pressed']}; color: {f['secondary']}; }}
    QPushButton#primaryButton {{
        background: {accent}; color: {accent_text}; border: 1px solid {accent};
    }}
    QPushButton#primaryButton:hover {{ background: {accent_color().lighter(108).name()}; }}
    QPushButton#primaryButton:disabled {{
        background: {f['control_pressed']}; color: {f['disabled']}; border: 1px solid {f['control_stroke']};
    }}
    QPushButton#hyperlinkButton {{
        background: transparent; color: {accent}; border: 1px solid transparent; padding: 0 8px;
    }}
    QPushButton#hyperlinkButton:hover {{ background: {f['control_hover']}; }}
    QComboBox {{ padding-right: 30px; min-width: 120px; }}
    QComboBox::drop-down {{ width: 30px; subcontrol-origin: padding; border: none; }}
    QComboBox::down-arrow {{ image: none; }}
    QComboBox QAbstractItemView, QListWidget, QMenu {{
        background: {f['card']}; color: {f['text']}; selection-background-color: {f['control_hover']};
        selection-color: {f['text']}; border: 1px solid {f['card_stroke']}; border-radius: 8px;
        outline: none;
    }}
    QListWidget {{ border-radius: 4px; }}
    QListWidget::item, QAbstractItemView::item {{ min-height: 32px; padding: 0 8px; border-radius: 4px; }}
    QLineEdit {{ selection-background-color: {accent}; selection-color: {accent_text};
                 border-bottom: 1px solid {f['strong_stroke']}; }}
    QLineEdit:focus {{ border-bottom: 2px solid {accent}; }}
    QPushButton:focus, QComboBox:focus, QListWidget:focus {{ border: 2px solid {f['focus']}; padding: 0 10px; }}
    QComboBox:focus {{ padding-right: 29px; }}
    QCheckBox::indicator {{ width: 18px; height: 18px; image: none; }}
    QCheckBox {{ min-height: 32px; spacing: 8px; padding: 0 4px; border: 2px solid transparent;
                 margin-left: -6px; }}
    QCheckBox:focus {{ border: 2px solid {f['focus']}; border-radius: 4px; }}
    QPushButton:disabled, QComboBox:disabled, QLineEdit:disabled, QListWidget:disabled {{
        color: {f['disabled']}; background: {f['control_pressed']};
    }}
    QScrollBar:vertical {{ width: 6px; background: transparent; margin: 4px 2px 4px 0; }}
    QScrollBar::handle:vertical {{ background: {f['strong_stroke']}; border-radius: 2px; min-height: 28px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QMenu {{ padding: 4px; }}
    QMenu::item {{ padding: 8px 24px 8px 12px; margin: 1px; border-radius: 4px; font-size: 14px; }}
    QMenu::item:selected {{ background: {f['control_hover']}; }}
    QMenu::separator {{ height: 1px; background: {f['card_stroke']}; margin: 4px 0; }}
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
        f = fluent()
        accent = accent_color().name()
        muted = f["disabled"]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        checked = self.isChecked()
        stroke = accent if checked and self.isEnabled() else f["strong_stroke"] if self.isEnabled() else muted
        fill = accent if checked and self.isEnabled() else f["control"]
        painter.setPen(QPen(QColor(stroke), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(QRectF(indicator).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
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
        f = fluent()
        text, selection = f["text"], f["control_hover"]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.hasFocus():
            painter.setPen(QPen(QColor(f["focus"]), 2))
        else:
            painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(selection) if self.underMouse() or self.isDown() else Qt.NoBrush)
        painter.drawRoundedRect(box, 4, 4)
        painter.setPen(QPen(QColor(text), 1.6, Qt.SolidLine, Qt.RoundCap))
        center = box.center()
        arm = 4.5
        painter.drawLine(center + QPointF(-arm, -arm), center + QPointF(arm, arm))
        painter.drawLine(center + QPointF(-arm, arm), center + QPointF(arm, -arm))
        painter.end()


class ToggleSwitch(QAbstractButton):
    """The Windows 11 toggle switch: On/Off text, then a 40x20 track with a sliding knob."""

    TRACK = QSize(40, 20)
    GAP = 12

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.toggled.connect(self.update)

    def _label_width(self) -> int:
        metrics = self.fontMetrics()
        return max(metrics.horizontalAdvance("On"), metrics.horizontalAdvance("Off"))

    def sizeHint(self) -> QSize:
        return QSize(self._label_width() + self.GAP + self.TRACK.width() + 6, 32)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        f = fluent()
        accent = accent_color()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        enabled, on, hover = self.isEnabled(), self.isChecked(), self.underMouse()
        font = self.font()
        font.setPixelSize(14)
        painter.setFont(font)
        painter.setPen(QColor(f["text"] if enabled else f["disabled"]))
        label = QRectF(0, 0, self._label_width(), self.height())
        painter.drawText(label, Qt.AlignVCenter | Qt.AlignLeft, "On" if on else "Off")

        track = QRectF(label.right() + self.GAP, (self.height() - self.TRACK.height()) / 2,
                       self.TRACK.width(), self.TRACK.height())
        radius = track.height() / 2
        if self.hasFocus():
            painter.setPen(QPen(QColor(f["focus"]), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(track.adjusted(-3, -3, 3, 3), radius + 3, radius + 3)
        if on and enabled:
            painter.setPen(Qt.NoPen)
            painter.setBrush(accent.lighter(108) if hover else accent)
            knob_color = QColor(on_accent())
        else:
            stroke = QColor(f["strong_stroke"] if enabled else f["disabled"])
            painter.setPen(QPen(stroke, 1))
            painter.setBrush(QColor(f["control_hover"] if hover and enabled else f["control"]))
            knob_color = stroke if not on else QColor(f["card"])
            if on:  # disabled but on
                painter.setBrush(QColor(f["disabled"]))
        painter.drawRoundedRect(track.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        diameter = 14 if hover and enabled else 12
        center_x = track.right() - radius if on else track.left() + radius
        painter.setPen(Qt.NoPen)
        painter.setBrush(knob_color)
        painter.drawEllipse(QPointF(center_x, track.center().y()), diameter / 2, diameter / 2)
        painter.end()


class SettingsCard(QFrame):
    """A Windows Community Toolkit style SettingsCard: header and description on the
    left, the setting's control on the right, 16 px padding and at least 68 px tall."""

    def __init__(self, header: str, description: str = "", control: QWidget | None = None,
                 icon: QWidget | None = None):
        super().__init__()
        self.setObjectName("settingsCard")
        self.setMinimumHeight(68)
        self.control = control
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(16)
        if icon is not None:
            layout.addWidget(icon, 0, Qt.AlignVCenter)
            layout.addSpacing(4)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addStretch(1)
        self.header = QLabel(header)
        self.header.setObjectName("cardHeader")
        self.header.setWordWrap(True)
        self.description = QLabel(description)
        self.description.setObjectName("cardDescription")
        self.description.setWordWrap(True)
        self.description.setTextFormat(Qt.PlainText)
        self.description.setVisible(bool(description))
        text.addWidget(self.header)
        text.addWidget(self.description)
        text.addStretch(1)
        layout.addLayout(text, 1)
        if control is not None:
            layout.addWidget(control, 0, Qt.AlignVCenter)
            if not control.accessibleName():
                control.setAccessibleName(header)

    def set_description(self, description: str):
        self.description.setText(description)
        self.description.setVisible(bool(description))
        if self.control is not None:
            self.control.setAccessibleDescription(description)


def heading(text: str, role: str = "dialogTitle") -> QLabel:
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
