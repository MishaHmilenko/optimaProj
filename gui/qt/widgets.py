"""Small reusable widgets: portrait (with placeholder), stat bar, card."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from gui.viewmodels import CardItem


def portrait_pixmap(item: CardItem, size: int) -> QPixmap:
    """The cached portrait file; if there is none - a circle in the
    element colour with the initials."""
    pixmap = QPixmap(item.image_path) if item.image_path else QPixmap()
    if not pixmap.isNull():
        return pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    placeholder = QPixmap(size, size)
    placeholder.fill(Qt.GlobalColor.transparent)
    painter = QPainter(placeholder)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(item.card.element_color))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(2, 2, size - 4, size - 4)
    painter.setPen(QColor("white"))
    font = QFont()
    font.setBold(True)
    font.setPixelSize(size // 3)
    painter.setFont(font)
    painter.drawText(placeholder.rect(), Qt.AlignmentFlag.AlignCenter, item.initials)
    painter.end()
    return placeholder


class StatBarWidget(QWidget):
    """Label + thin bar filled to StatBar.ratio + value text."""

    def __init__(self, label: str, ratio: float, text: str, color: str, parent=None) -> None:
        super().__init__(parent)
        self._label, self._ratio, self._text, self._color = label, ratio, text, QColor(color)
        self.setMinimumHeight(16)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self.height()
        label_w, text_w = 38, 62
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(0, 0, label_w, h, Qt.AlignmentFlag.AlignVCenter, self._label)
        bar = QRectF(label_w, h / 2 - 3, max(10, self.width() - label_w - text_w - 6), 6)
        path = QPainterPath()
        path.addRoundedRect(bar, 3, 3)
        painter.fillPath(path, QColor(128, 128, 128, 60))
        filled = QPainterPath()
        filled.addRoundedRect(QRectF(bar.x(), bar.y(), bar.width() * self._ratio, bar.height()), 3, 3)
        painter.fillPath(filled, self._color)
        painter.drawText(int(bar.right()) + 6, 0, text_w, h, Qt.AlignmentFlag.AlignVCenter, self._text)
        painter.end()


class CardWidget(QFrame):
    """One character card in the scrolling list: portrait, name and
    stars, short info and the main stat bars."""

    clicked = pyqtSignal(object)

    PORTRAIT = 84

    def __init__(self, item: CardItem, parent=None) -> None:
        super().__init__(parent)
        self.item = item
        card = item.card
        self.setObjectName("card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.set_selected(False)

        picture = QLabel()
        picture.setFixedSize(self.PORTRAIT, self.PORTRAIT)
        picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        picture.setPixmap(portrait_pixmap(item, self.PORTRAIT))
        picture.setToolTip(item.image_path or "портрет ще не завантажено")

        name = QLabel(f"<b>{card.name}</b> <span style='color:{card.rarity_color}'>{card.stars}</span>")
        name.setTextFormat(Qt.TextFormat.RichText)
        name.setStyleSheet("font-size: 15px;")
        info = QLabel(item.short_info or ("власний персонаж" if item.source == "mine" else ""))
        info.setStyleSheet("color: palette(mid);")
        title = QLabel(card.subtitle.split(" · ")[0] if card.subtitle else "")
        title.setStyleSheet("font-style: italic; color: palette(mid);")

        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(name)
        if title.text() and title.text() != card.element:
            text.addWidget(title)
        text.addWidget(info)
        for bar in card.stats[:4]:
            text.addWidget(StatBarWidget(bar.label, bar.ratio, bar.text, card.element_color))

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 8, 10, 8)
        row.addWidget(picture, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(text, 1)

    def set_selected(self, selected: bool) -> None:
        color = self.item.card.element_color
        width = 3 if selected else 1
        self.setStyleSheet(f"#card {{ border: {width}px solid {color if selected else 'palette(mid)'};"
                           f" border-left: 6px solid {color}; border-radius: 8px; }}")

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        self.clicked.emit(self.item)
        super().mousePressEvent(event)
