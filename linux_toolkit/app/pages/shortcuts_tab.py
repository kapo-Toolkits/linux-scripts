"""System ▸ Shortcuts: put programs' launchers on the Desktop, or take them off."""
from __future__ import annotations

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ...core.errors import ToolkitError
from ...integrations import shortcuts
from ..texts import t
from ..widgets import button, label
from .updates import fill, table


class ShortcutsTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("pageBody")
        self.window_ = window
        self.ctx = window.ctx
        self.items: list = []
        self.desktop = ""
        self.stale = True
        box = QVBoxLayout(self)
        box.setSpacing(8)
        box.addWidget(label(t("shortcuts.note"), "muted"))
        self.where = label("", "muted")
        box.addWidget(self.where)
        self.table = table([t("shortcuts.col_name"), t("shortcuts.col_source"), t("shortcuts.col_desktop")])
        self.table.setMinimumHeight(260)
        self.table.itemChanged.connect(lambda *_: self._buttons())
        box.addWidget(self.table, 1)
        line = QHBoxLayout()                    # two rows: Georgian labels do not fit one at the smallest width
        self.add = button(t("shortcuts.add"), self.put, primary=True)
        self.remove = button(t("shortcuts.remove"), self.take)
        line.addWidget(self.add)
        line.addWidget(self.remove)
        line.addStretch(1)
        box.addLayout(line)
        line = QHBoxLayout()
        for widget in (button(t("shortcuts.all"), lambda: self.check(True)),
                       button(t("shortcuts.none"), lambda: self.check(False)),
                       button(t("shortcuts.open"), self.open_folder)):
            line.addWidget(widget)
        line.addStretch(1)
        box.addLayout(line)
        self.result = label("")
        box.addWidget(self.result)
        self._buttons()

    def shown(self):
        if self.stale:
            self.reload()

    def reload(self):
        self.stale = False
        language = self.ctx.settings.language[:2]

        def read():
            desktop = shortcuts.folder()
            return desktop, shortcuts.listing(language, desktop)

        self.window_.background.run(read, self._loaded, self.window_.show_error)

    def _loaded(self, answer):
        ticked = set(self.checked())
        self.desktop, self.items = answer
        self.where.setText(t("shortcuts.folder", path=self.desktop))
        self.table.blockSignals(True)
        fill(self.table, [(i.name, t("shortcuts.source_" + i.source), t("common.yes" if i.on_desktop else "common.no"))
                          for i in self.items])
        for row, item in enumerate(self.items):
            cell = self.table.item(row, 0)
            cell.setFlags(cell.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            cell.setCheckState(Qt.CheckState.Checked if item.id in ticked else Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._buttons()

    def checked(self) -> list:
        return [item.id for row, item in enumerate(self.items)
                if self.table.item(row, 0) and self.table.item(row, 0).checkState() == Qt.CheckState.Checked]

    def check(self, value: bool):
        for row in range(self.table.rowCount()):
            self.table.item(row, 0).setCheckState(Qt.CheckState.Checked if value else Qt.CheckState.Unchecked)

    def _buttons(self):
        any_ticked = bool(self.checked())
        self.add.setEnabled(any_ticked)
        self.remove.setEnabled(any_ticked)

    def _apply(self, function):
        names = {i.id: i.name for i in self.items}
        try:
            results = function(self.checked(), self.desktop)
        except ToolkitError as exc:
            self.window_.show_error(exc)
        else:
            self.result.setText("\n".join(t("shortcuts.did_" + outcome, name=names[i], path=path or "")
                                          for i, outcome, path in results))
        self.reload()

    def put(self):
        self._apply(shortcuts.add)

    def take(self):
        self._apply(shortcuts.remove)

    def open_folder(self):
        if self.desktop:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.desktop))
