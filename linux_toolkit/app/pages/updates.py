from __future__ import annotations

from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QTableWidget, QTableWidgetItem

from ...core.errors import ToolkitError
from ..texts import error_text, t
from ..widgets import Page, button, label


def table(headers: list) -> QTableWidget:
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.verticalHeader().hide()
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    widget.setTabKeyNavigation(False)
    return widget


def fill(widget: QTableWidget, rows: list) -> None:
    widget.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))               # long commands and paths do not fit
            widget.setItem(r, c, item)


class UpdatesPage(Page):
    key = "updates"

    def __init__(self, window):
        super().__init__(window, t("nav.updates"), scrolling=False)
        self.sources = [p for p in (self.ctx.system.native, "flatpak", "snap")
                        if p and self.ctx.providers[p].is_available()]
        self.rows: list = []
        line = QHBoxLayout()
        self.check = button(t("updates.check"), self.look, primary=True)
        line.addWidget(self.check)
        native = self.ctx.system.native
        if native in self.sources:
            line.addWidget(button(t("updates.refresh_lists"), lambda: self._plan(lambda: self.ctx.providers[native].refresh(), native)))
        for source in self.sources:
            line.addWidget(button(t("updates.all", source=source),
                                  lambda s=source: self._plan(lambda: self.ctx.providers[s].update(None), s)))
        line.addStretch(1)
        self.top.addLayout(line)
        self.summary = label(t("updates.not_checked"), "muted")
        self.top.addWidget(self.summary)
        self.table = table([t("updates.col_name"), t("updates.col_source"), t("updates.col_old"), t("updates.col_new")])
        self.body.addWidget(self.table, 1)
        foot = QHBoxLayout()
        self.selected = button(t("updates.selected"), self.update_selected)
        self.selected.setEnabled(False)
        self.table.itemSelectionChanged.connect(lambda: self.selected.setEnabled(bool(self.table.selectedItems())))
        foot.addWidget(self.selected)
        foot.addStretch(1)
        self.body.addLayout(foot)

    def look(self):
        providers, sources = self.ctx.providers, self.sources

        def read():
            rows, problems = [], []
            for source in sources:
                try:
                    rows += [(p.name, source, p.version, p.new_version) for p in providers[source].list_updates()]
                except ToolkitError as exc:
                    problems.append((source, exc))
            return rows, problems

        self.check.setEnabled(False)
        self.summary.setText(t("common.loading"))
        self.window_.background.run(read, self._found, self.window_.show_error)

    def _found(self, answer):
        self.rows, problems = answer
        self.check.setEnabled(True)
        fill(self.table, self.rows)
        lines = [t("updates.found", count=len(self.rows)) if self.rows else t("updates.none")]
        lines += [t("updates.source_failed", source=s, reason=error_text(e)) for s, e in problems]
        self.summary.setText("\n".join(lines))

    def _plan(self, make, source):
        self.window_.run_plan(make, source)

    def update_selected(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.rows):
            name, source = self.rows[row][:2]
            self._plan(lambda: self.ctx.providers[source].update([name]), name)

    def system_changed(self):
        if self.rows:
            self.rows = []
            fill(self.table, [])
            self.summary.setText(t("updates.not_checked"))
            self.check.setEnabled(True)
