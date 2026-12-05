"""Shared colors and styling for Octopet windows."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QLabel, QStyle, QStyleOptionButton, QVBoxLayout


def dark_mode() -> bool:
    return QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light


def colors() -> tuple[str, str, str, str, str, str, str]:
    if dark_mode():
        return "#10141e", "#181e2b", "#eef2fa", "#aebbd0", "#3e4c65", "#a4aaff", "#282f46"
    return "#f2f5fa", "#ffffff", "#192235", "#4b5a70", "#8896aa", "#4548b8", "#e6e9fa"


def window_style() -> str:
    background, card, text, muted, edge, accent, selection = colors()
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
