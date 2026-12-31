"""The sidebar's line for a registered companion app (companion_app.py): a coloured dot, "<app>: <state>", and the reason under it for a fault. A click asks for its window."""
from __future__ import annotations
import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .. import companion_app
from . import theme

TEXT_WIDTH = 150                          # pixels for the words beside the dot and under it
DOT_COLOURS = {"asleep": theme.DIM, "loading": theme.AMBER, "on_air": theme.GREEN, "fault": theme.RED, companion_app.NOT_RUNNING: theme.DIM}


class CompanionLine(QWidget):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 6, 4, 0)
        outer.setSpacing(1)
        first = QHBoxLayout()
        first.setSpacing(7)
        outer.addLayout(first)
        self.dot = QLabel()
        first.addWidget(self.dot)
        self.text = QLabel()
        self.text.setObjectName("small")
        first.addWidget(self.text, 1)
        self.reason = QLabel()
        self.reason.setObjectName("small")
        self.reason.setContentsMargins(17, 0, 0, 0)
        outer.addWidget(self.reason)
        for label in (self.text, self.reason):
            label.setTextFormat(Qt.PlainText)                  # the words are another program's
            label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)        # a long text never widens the sidebar
            label.ensurePolished()                             # so the text is measured in the style sheet's font
        self.reason.hide()

    def show_state(self, name: str, state: str, reason: str) -> None:
        if state == companion_app.NOT_RUNNING:
            self.dot.setText("\u25cb")
        else:
            self.dot.setText("\u25cf")
        self.dot.setStyleSheet(f"color:{DOT_COLOURS[state]};")
        # One line each, so that it fits under the cards in the smallest window: the name gives way to the state, the reason ends in dots.
        state_text = f": {companion_app.STATE_WORDS[state]}"
        metrics = self.text.fontMetrics()
        name_width = TEXT_WIDTH - metrics.horizontalAdvance(state_text)
        self.text.setText(metrics.elidedText(name, Qt.ElideRight, name_width) + state_text)
        tip = ""
        if reason:
            tip = "<qt>" + html.escape(reason) + "</qt>"       # shown as written, never read as markup
        self.setToolTip(tip)
        self.reason.setText(self.reason.fontMetrics().elidedText(reason, Qt.ElideRight, TEXT_WIDTH))
        self.reason.setVisible(state == "fault" and bool(reason))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
