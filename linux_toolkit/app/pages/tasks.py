from __future__ import annotations

import time

from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QProgressBar

from ...core.hints import failure_hint
from ..texts import t
from ..widgets import Page, button, label
from .updates import fill, table


class TasksPage(Page):
    key = "tasks"

    def __init__(self, window):
        super().__init__(window, t("nav.tasks"), scrolling=False)
        self.body.addWidget(label(t("tasks.running"), "sectionTitle"))
        self.current = table([t("tasks.col_task"), t("tasks.col_state"), t("tasks.col_step")])
        self.current.itemSelectionChanged.connect(self._show_selected)
        self.body.addWidget(self.current, 2)
        line = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.cancel = button(t("common.cancel"), self.cancel_selected)
        line.addWidget(self.progress, 1)
        line.addWidget(self.cancel)
        self.body.addLayout(line)
        self.note = label("", "muted")
        self.body.addWidget(self.note)
        self.body.addWidget(label(t("tasks.output"), "sectionTitle"))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(2000)
        self.output.setTabChangesFocus(True)
        self.body.addWidget(self.output, 3)
        self.body.addWidget(label(t("tasks.history"), "sectionTitle"))
        self.history = table([t("tasks.col_when"), t("tasks.col_task"), t("tasks.col_state")])
        self.history.itemSelectionChanged.connect(self._show_history)
        self.body.addWidget(self.history, 2)
        self.past: list = []
        self.refresh()
        self.load_history()

    def shown(self):
        self.refresh()
        self.load_history()

    def selected(self):
        row = self.current.currentRow()
        tasks = list(reversed(self.ctx.tasks.tasks))
        return tasks[row] if 0 <= row < len(tasks) else None

    def _title(self, task):
        return t("op.title", operation=t("op." + task.plan.operation), name=task.title)

    def refresh(self):
        keep = self.selected()
        tasks = list(reversed(self.ctx.tasks.tasks))
        self.current.blockSignals(True)
        fill(self.current, [(self._title(x), t("state." + x.state),
                             t("tasks.step", step=min(x.step + 1, len(x.plan.steps)), total=len(x.plan.steps))) for x in tasks])
        if tasks:
            self.current.selectRow(tasks.index(keep) if keep in tasks else 0)
        self.current.blockSignals(False)
        self._update_controls()

    def _update_controls(self):
        task = self.selected()
        running = bool(task and task.state == "running")
        self.cancel.setEnabled(bool(task and task.active and not task.cancel_event.is_set()))
        # package managers do not report how far they are: steps are counted, a running step only shows activity
        self.progress.setRange(0, 0 if running else 1)
        self.progress.setValue(1 if task and task.state == "succeeded" else 0)
        hint = failure_hint("".join(task.output)) if task and task.state == "failed" else ""
        self.note.setText(t("tasks.cancel_admin") if running and task.privileged_running else t(hint) if hint else "")
        self.note.setWordWrap(True)

    def _show_selected(self):
        task = self.selected()
        self.output.setPlainText((task.plan.preview() + "\n\n" + "".join(task.output)) if task else "")
        self._update_controls()

    def cancel_selected(self):
        task = self.selected()
        if task:
            self.ctx.tasks.cancel(task)

    def on_task(self, task, line):
        if line is None:
            self.refresh()
            if not task.active:
                self.load_history()
            if task is self.selected():
                self._show_selected()
        elif task is self.selected():
            self.output.appendPlainText(line.rstrip("\n"))

    def load_history(self):
        self.past = self.ctx.history.latest(100)
        fill(self.history, [(time.strftime("%Y-%m-%d %H:%M", time.localtime(r["finished"])),
                             f"{r['operation']} {r['target']} ({r['source']})", t("state." + r["state"])) for r in self.past])

    def _show_history(self):
        row = self.history.currentRow()
        if 0 <= row < len(self.past):
            self.output.setPlainText(self.past[row]["commands"] + "\n\n" + self.past[row]["output"])
