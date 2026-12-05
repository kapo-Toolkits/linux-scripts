"""Small shared building blocks."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .texts import t


class WrapLabel(QLabel):
    """A wrapping label that keeps the height its lines need (nested layouts in a scroll area lose it)."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.wordWrap():
            needed = self.heightForWidth(self.width())
            if needed > 0 and needed != self.minimumHeight():
                self.setMinimumHeight(needed)


def label(text: str = "", name: str = "", wrap: bool = True) -> QLabel:
    widget = WrapLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)      # names and messages from outside are never read as markup
    widget.setWordWrap(wrap)
    if name:
        widget.setObjectName(name)
    return widget


def button(text: str, on_click=None, primary: bool = False) -> QPushButton:
    widget = QPushButton(text)
    widget.setAutoDefault(False)
    if primary:
        widget.setObjectName("primary")
    if on_click:
        widget.clicked.connect(lambda *_: on_click())
    return widget


def badge(text: str, kind: str) -> QLabel:
    widget = label(text, wrap=False)
    set_badge(widget, text, kind)
    return widget


def set_badge(widget: QLabel, text: str, kind: str) -> None:
    widget.setText(text)
    widget.setProperty("badge", kind)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class Card(QFrame):
    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(14, 12, 14, 12)
        self.box.setSpacing(6)
        if title:
            self.box.addWidget(label(title, "cardTitle"))

    def text(self, value: str, name: str = "") -> QLabel:
        widget = label(value, name)
        self.box.addWidget(widget)
        return widget

    def row(self, *widgets, stretch_first: bool = False) -> QHBoxLayout:
        line = QHBoxLayout()
        for index, widget in enumerate(widgets):
            line.addWidget(widget, 1 if stretch_first and index == 0 else 0)
        if not stretch_first:
            line.addStretch(1)
        self.box.addLayout(line)
        return line


def clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


class Page(QWidget):
    """A page: title, optional fixed controls, and a scrolling body."""
    key = ""

    def __init__(self, window, title: str, scrolling: bool = True):
        super().__init__()
        self.setObjectName("page")
        self.window_ = window
        self.ctx = window.ctx
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 12)
        outer.setSpacing(10)
        outer.addWidget(label(title, "pageTitle"))
        self.top = QVBoxLayout()
        outer.addLayout(self.top)
        host = QWidget()
        host.setObjectName("pageBody")
        self.body = QVBoxLayout(host)
        self.body.setContentsMargins(0, 0, 6, 0)
        self.body.setSpacing(10)
        if scrolling:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setWidget(host)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            outer.addWidget(area, 1)
        else:
            outer.addWidget(host, 1)

    def shown(self) -> None:
        """Called when the page is opened."""

    def system_changed(self) -> None:
        """Called when a task finished: installed software may differ now."""


def message(parent, icon, title: str, text: str) -> None:
    """A message whose button speaks the chosen language (Qt ships no Georgian for its own buttons)."""
    box = QMessageBox(icon, title, text, QMessageBox.StandardButton.NoButton, parent)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.addButton(t("common.ok"), QMessageBox.ButtonRole.AcceptRole)
    box.exec()


def ask(parent, title: str, text: str) -> bool:
    box = QMessageBox(QMessageBox.Icon.Question, title, text, QMessageBox.StandardButton.NoButton, parent)
    box.setTextFormat(Qt.TextFormat.PlainText)
    yes = box.addButton(t("common.yes"), QMessageBox.ButtonRole.YesRole)
    box.setDefaultButton(box.addButton(t("common.no"), QMessageBox.ButtonRole.NoRole))
    box.exec()
    return box.clickedButton() is yes
