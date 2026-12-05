"""System ▸ Autostart: what starts when you log in."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QSpinBox, QVBoxLayout, QWidget)

from ...core.errors import ToolkitError
from ...integrations import autostart
from ..texts import t
from ..widgets import button, label
from .updates import fill, table


def _buttons(dialog: QDialog) -> QHBoxLayout:
    line = QHBoxLayout()
    line.addStretch(1)
    line.addWidget(button(t("common.cancel"), dialog.reject))
    dialog.add = button(t("autostart.add"), dialog.accept, primary=True)
    line.addWidget(dialog.add)
    return line


class ApplicationDialog(QDialog):
    def __init__(self, applications: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("autostart.add_app"))
        self.resize(460, 500)
        box = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("software.search"))
        self.search.setAccessibleName(t("software.search"))
        box.addWidget(self.search)
        self.list = QListWidget()
        for name, path in applications:
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.list.addItem(item)
        box.addWidget(self.list, 1)
        box.addLayout(_buttons(self))
        self.add.setEnabled(False)
        self.list.itemSelectionChanged.connect(lambda: self.add.setEnabled(self.chosen() is not None))
        self.list.itemDoubleClicked.connect(lambda *_: self.accept())
        self.search.textChanged.connect(self._filter)

    def _filter(self, text: str):
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(text.lower() not in item.text().lower())
        self.add.setEnabled(self.chosen() is not None)

    def chosen(self):
        """(name, desktop file) of the selected, visible line, else None."""
        for item in self.list.selectedItems():
            if not item.isHidden():
                return item.text(), item.data(Qt.ItemDataRole.UserRole)
        return None


class CommandDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("autostart.add_command"))
        self.setMinimumWidth(520)
        box = QVBoxLayout(self)
        form = QFormLayout()
        self.name, self.command, self.delay = QLineEdit(), QLineEdit(), QSpinBox()
        self.delay.setRange(0, 600)
        for text, widget in (("autostart.name", self.name), ("autostart.command", self.command),
                             ("autostart.delay", self.delay)):
            widget.setAccessibleName(t(text))
            form.addRow(label(t(text), wrap=False), widget)
        box.addLayout(form)
        box.addWidget(label(t("autostart.command_hint"), "muted"))
        box.addLayout(_buttons(self))


class AutostartTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("pageBody")
        self.window_ = window
        self.ctx = window.ctx
        self.entries: list = []
        self.stale = True
        box = QVBoxLayout(self)
        box.setSpacing(8)
        box.addWidget(label(t("autostart.note"), "muted"))
        line = QHBoxLayout()
        line.addWidget(button(t("autostart.add_app"), self.add_application))
        line.addWidget(button(t("autostart.add_command"), self.add_command))
        line.addWidget(button(t("common.refresh"), self.reload))
        line.addStretch(1)
        box.addLayout(line)
        self.others = QCheckBox(t("autostart.others"))
        self.others.toggled.connect(lambda *_: self.reload())
        box.addWidget(self.others)
        self.table = table([t("autostart.col_state"), t("autostart.col_name"), t("autostart.col_where"),
                            t("autostart.col_running"), t("autostart.col_command")])
        self.table.setMinimumHeight(260)
        self.table.itemSelectionChanged.connect(self._selection)
        box.addWidget(self.table, 1)
        line = QHBoxLayout()
        self.toggle = button(t("autostart.turn_off"), self.switch, primary=True)
        self.start = button(t("autostart.start"), self.start_now)
        self.stop = button(t("autostart.stop"), self.stop_now)
        self.remove = button(t("autostart.remove"), self.remove_entry)
        for widget in (self.toggle, self.start, self.stop, self.remove):
            line.addWidget(widget)
        line.addStretch(1)
        box.addLayout(line)
        self._selection()

    def shown(self):
        if self.stale:
            self.reload()

    def reload(self):
        self.stale = False
        language, others = self.ctx.settings.language[:2], self.others.isChecked()
        self.window_.background.run(lambda: autostart.entries(language, others), self._loaded, self.window_.show_error)

    def _loaded(self, entries):
        chosen = self.selected()
        self.entries = entries
        rows = []
        for e in entries:
            state = t("autostart.on") if e["enabled"] else t("autostart.why_" + e["why"])
            rows.append((state, e["name"] + (" ⚠" if e["critical"] else ""), t("autostart.scope_" + e["scope"]),
                         t("common.yes") if e["running"] else "", e["exec"]))
        self.table.clearSelection()
        fill(self.table, rows)
        for row, e in enumerate(entries):
            if chosen and e["id"] == chosen["id"]:
                self.table.selectRow(row)
        self._selection()

    def selected(self):
        rows = {i.row() for i in self.table.selectedItems()}
        row = rows.pop() if rows else -1
        return self.entries[row] if 0 <= row < len(self.entries) else None

    def _selection(self):
        e = self.selected()
        self.toggle.setText(t("autostart.turn_on" if e and not e["enabled"] else "autostart.turn_off"))
        self.remove.setText(t("autostart.reset" if e and e["scope"] == "changed" else "autostart.remove"))
        # "not for this desktop" and "program missing" are not a switch: turning on would change nothing
        self.toggle.setEnabled(bool(e) and e["why"] in ("", "off"))
        self.start.setEnabled(bool(e and e["exec"]))
        self.stop.setEnabled(bool(e and e["running"]))
        self.remove.setEnabled(bool(e) and e["scope"] != "system")

    def _change(self, function) -> bool:
        try:
            function()
        except ToolkitError as exc:
            self.window_.show_error(exc)
            return False
        finally:
            self.reload()
        return True

    def switch(self):
        e = self.selected()
        if not e:
            return
        on = not e["enabled"]
        if not on and e["critical"] and not self.window_.ask(e["name"], t("autostart.ask_critical", name=e["name"])):
            return
        self._change(lambda: autostart.set_enabled(e, on))

    def remove_entry(self):
        e = self.selected()
        if not e:
            return
        key = "autostart.ask_reset" if e["scope"] == "changed" else "autostart.ask_remove"
        if self.window_.ask(e["name"], t(key, name=e["name"])):
            self._change(lambda: autostart.remove(e))

    def start_now(self):
        e = self.selected()
        if e and self.window_.ask(e["name"], t("autostart.ask_start", command=e["exec"])):
            if self._change(lambda: autostart.start(e)):
                self.window_.notify(t("notify.opened", name=e["name"]))

    def stop_now(self):
        e = self.selected()
        if not e:
            return
        pids = autostart.running(e)
        if not pids:
            self.window_.notify(t("autostart.not_running", name=e["name"]))
            self.reload()
        elif self.window_.ask(e["name"], t("autostart.ask_stop", count=len(pids), name=e["name"])):
            self._change(lambda: autostart.stop(pids))

    def add_application(self):
        language = self.ctx.settings.language[:2]

        def choose(applications):
            dialog = ApplicationDialog(applications, self)
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.chosen():
                name, path = dialog.chosen()
                if self._change(lambda: autostart.add_application(path)):
                    self.window_.notify(t("autostart.added", name=name))

        self.window_.background.run(lambda: autostart.applications(language), choose, self.window_.show_error)

    def add_command(self):
        dialog = CommandDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name, command, delay = dialog.name.text(), dialog.command.text(), dialog.delay.value()
        if self._change(lambda: autostart.add_command(name, command, delay)):
            self.window_.notify(t("autostart.added", name=name.strip()))
