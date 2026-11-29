"""Small reusable widgets."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from . import theme


def pill_style(color: str, filled: bool = True) -> str:
    if filled:
        return (f"background:{color}; color:#0b0e13; border-radius:3px; padding:3px 10px; "
                "font-weight:700;")
    return f"border:1px solid {color}; color:{color}; border-radius:3px; padding:3px 10px;"


class Pill(QLabel):
    def __init__(self, text: str = "", color: str = theme.DIM) -> None:
        super().__init__(text)
        self.setAlignment(Qt.AlignCenter)
        self.set(text, color)

    def set(self, text: str, color: str, filled: bool = True) -> None:
        self.setText(text)
        self.setStyleSheet(pill_style(color, filled))


class Tile(QFrame):
    """Title + big value (+ optional detail line)."""

    def __init__(self, title: str, with_detail: bool = False) -> None:
        super().__init__()
        self.setObjectName("tile")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(2)
        self.title = QLabel(title.upper())
        self.title.setObjectName("tileTitle")
        self.value = QLabel("--")
        self.value.setObjectName("tileValue")
        lay.addWidget(self.title)
        lay.addWidget(self.value)
        self.detail = None
        if with_detail:
            self.detail = QLabel("")
            self.detail.setWordWrap(True)
            self.detail.setStyleSheet(f"color:{theme.DIM}; font-size:12px;")
            lay.addWidget(self.detail)

    def set(self, value: str, color: str = theme.TEXT, detail: str | None = None) -> None:
        self.value.setText(value)
        self.value.setStyleSheet(f"color:{color};")
        if self.detail is not None and detail is not None:
            self.detail.setText(detail)
