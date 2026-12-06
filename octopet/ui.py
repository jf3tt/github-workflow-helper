"""Shared colors and styling for Octopet windows."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPolygonF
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


def colors() -> tuple[str, str, str, str, str, str, str]:
    if dark_mode():
        return "#10141e", "#181e2b", "#eef2fa", "#aebbd0", "#3e4c65", "#a4aaff", "#282f46"
    return "#f2f5fa", "#ffffff", "#192235", "#4b5a70", "#8896aa", "#4548b8", "#e6e9fa"


def hairline_color() -> str:
    return "#2a3346" if dark_mode() else "#dde2ec"


def window_style() -> str:
    background, card, text, muted, edge, accent, selection = colors()
    hairline = hairline_color()
    return f"""
    QDialog {{ background: {background}; color: {text}; }}
    QLabel, QCheckBox {{ color: {text}; }}
    QLabel#pageTitle {{ font-size: 25px; font-weight: bold; }}
    QLabel#sectionTitle {{ font-size: 15px; font-weight: bold; }}
    QLabel#secondaryText {{ color: {muted}; }}
    QFrame#settingsCard {{ background: {card}; border: 1px solid {edge}; border-radius: 12px; }}
    QScrollArea#settingsScroll, QWidget#settingsBody {{ background: transparent; border: none; }}
    QPushButton, QToolButton, QLineEdit, QComboBox {{
        background: {card}; color: {text}; border: 2px solid {edge};
        border-radius: 7px; min-height: 32px; padding: 2px 10px;
    }}
    QComboBox {{ padding-right: 24px; }}
    QComboBox::drop-down {{ width: 24px; subcontrol-origin: padding; border: none; }}
    QComboBox::down-arrow {{ image: none; }}
    QComboBox QAbstractItemView, QListWidget, QMenu {{
        background: {card}; color: {text}; selection-background-color: {selection};
        selection-color: {text}; border: 1px solid {edge}; border-radius: 7px;
        outline: none;
    }}
    QListWidget::item, QAbstractItemView::item {{ min-height: 28px; padding: 2px 6px; }}
    QLineEdit {{ selection-background-color: {selection}; selection-color: {text}; }}
    QPushButton:hover, QComboBox:hover {{ background: {selection}; }}
    QPushButton#primaryButton {{ background: {accent}; color: {background}; font-weight: bold; }}
    QPushButton#primaryButton:hover {{ background: {selection}; color: {text}; }}
    QPushButton:focus, QToolButton:focus, QComboBox:focus, QLineEdit:focus, QListWidget:focus {{
        border: 2px solid {accent};
    }}
    QCheckBox::indicator {{ width: 16px; height: 16px; image: none; }}
    QCheckBox {{ min-height: 28px; spacing: 9px; padding: 1px 5px; border: 2px solid transparent; }}
    QCheckBox:focus {{ border: 2px solid {accent}; border-radius: 6px; }}
    QPushButton:disabled, QCheckBox:disabled, QComboBox:disabled,
    QLineEdit:disabled, QListWidget:disabled {{ color: {muted}; background: {background}; }}
    QScrollBar:vertical {{ width: 9px; background: transparent; margin: 2px 0; }}
    QScrollBar::handle:vertical {{ background: {edge}; border-radius: 4px; min-height: 28px; }}
    QScrollBar::handle:vertical:hover {{ background: {muted}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QMenu {{ padding: 4px; }}
    QMenu::item {{ padding: 7px 24px 7px 12px; margin: 1px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {selection}; }}
    QMenu::separator {{ height: 1px; background: {edge}; margin: 4px 7px; }}
    QLabel#appTitle {{ font-size: 20px; font-weight: bold; }}
    QLabel#groupTitle {{ color: {muted}; font-size: 12px; font-weight: bold; padding: 0 4px; }}
    QLabel#rowTitle {{ font-size: 13px; }}
    QLabel#rowDetail {{ color: {muted}; font-size: 12px; }}
    QFrame#settingsGroup {{ background: {card}; border: 1px solid {hairline}; border-radius: 10px; }}
    QFrame#rowSeparator {{ background: {hairline}; border: none; max-height: 1px; min-height: 1px; }}
    QWidget#settingsRow {{ background: transparent; }}
    QFrame#settingsGroup QPushButton, QFrame#settingsGroup QComboBox {{
        border-width: 1px; min-height: 28px; padding: 2px 12px;
    }}
    QFrame#settingsGroup QComboBox {{ padding-right: 26px; }}
    QFrame#settingsGroup QPushButton:focus, QFrame#settingsGroup QComboBox:focus {{ border: 2px solid {accent}; }}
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
        stroke = accent if checked and self.isEnabled() else edge
        fill = accent if checked and self.isEnabled() else card
        painter.setPen(QPen(QColor(stroke), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(indicator.adjusted(0, 0, -1, -1), 3, 3)
        if checked:
            x = indicator.x()
            y = indicator.y()
            width = indicator.width()
            height = indicator.height()
            painter.setPen(QPen(QColor(background if self.isEnabled() else muted), 1.7,
                                Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolyline(QPolygonF([QPointF(x + width * 0.24, y + height * 0.50),
                                            QPointF(x + width * 0.43, y + height * 0.68),
                                            QPointF(x + width * 0.75, y + height * 0.30)]))
        painter.end()


class Switch(QAbstractButton):
    """An on/off toggle drawn as a pill with a sliding knob."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(44, 26)

    def paintEvent(self, event):
        background, card, _, muted, edge, accent, _ = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        track = QRectF(3, 3, self.width() - 6, self.height() - 6)
        on = self.isChecked()
        if not self.isEnabled():
            fill, border, knob = QColor(background), QColor(edge), QColor(edge)
        elif on:
            fill, border, knob = QColor(accent), QColor(accent), QColor(background)
        else:
            fill, border, knob = QColor(card), QColor(muted), QColor(muted)
        if self.hasFocus():
            painter.setPen(QPen(QColor(accent), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2),
                                    (self.height() - 2) / 2, (self.height() - 2) / 2)
        painter.setPen(QPen(border, 1.2))
        painter.setBrush(fill)
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        diameter = track.height() - 8 if on else track.height() - 10
        x = track.right() - 4 - diameter if on else track.left() + 5
        painter.setPen(Qt.NoPen)
        painter.setBrush(knob)
        painter.drawEllipse(QRectF(x, track.center().y() - diameter / 2, diameter, diameter))
        painter.end()


class SettingsGroup(QWidget):
    """A titled card of settings rows separated by hairlines."""

    def __init__(self, title: str):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        outer.addWidget(heading(title.upper(), "groupTitle"))
        self.card = QFrame()
        self.card.setObjectName("settingsGroup")
        self._rows = QVBoxLayout(self.card)
        self._rows.setContentsMargins(14, 4, 14, 4)
        self._rows.setSpacing(0)
        outer.addWidget(self.card)

    def add_row(self, title: str, detail: str = "", control: QWidget | None = None) -> SettingsRow:
        if self._rows.count():
            separator = QFrame()
            separator.setObjectName("rowSeparator")
            self._rows.addWidget(separator)
        row = SettingsRow(title, detail, control)
        self._rows.addWidget(row)
        return row


class SettingsRow(QWidget):
    """A setting's name and explanation on the left and its control on the right."""

    def __init__(self, title: str, detail: str = "", control: QWidget | None = None):
        super().__init__()
        self.setObjectName("settingsRow")
        self.control = control
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 10)
        layout.setSpacing(16)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = heading(title, "rowTitle")
        self.detail = heading(detail, "rowDetail")
        self.detail.setVisible(bool(detail))
        text.addWidget(self.title)
        text.addWidget(self.detail)
        layout.addLayout(text, 1)
        if control is not None:
            layout.addWidget(control, 0, Qt.AlignVCenter)
            control.setAccessibleName(title)
            if detail:
                control.setAccessibleDescription(detail)
            if isinstance(control, Switch):
                self.setCursor(Qt.PointingHandCursor)

    def set_detail(self, detail: str):
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))
        if self.control is not None:
            self.control.setAccessibleDescription(detail)

    def mouseReleaseEvent(self, event):
        # Clicking the label of a switch toggles it, as with a checkbox label.
        if isinstance(self.control, Switch) and self.control.isEnabled() and event.button() == Qt.LeftButton:
            self.control.click()
        super().mouseReleaseEvent(event)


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


def section(title: str, parent: QVBoxLayout) -> QVBoxLayout:
    card = QFrame()
    card.setObjectName("settingsCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(15, 12, 15, 12)
    layout.setSpacing(7)
    layout.addWidget(heading(title, "sectionTitle"))
    parent.addWidget(card)
    return layout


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
