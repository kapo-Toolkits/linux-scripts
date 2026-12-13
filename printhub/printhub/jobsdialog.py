"""The jobs window: what is waiting at the printer, with one-click pause, resume and cancel."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import jobs

_BUTTONS = {jobs.PENDING: ("pause", "cancel"), jobs.PROCESSING: ("pause", "cancel"),
            jobs.HELD: ("resume", "cancel"), jobs.STOPPED: ("retry", "cancel")}
_ICONS = {"pause": "⏸", "resume": "▶", "retry": "↻", "cancel": "✕"}


class JobsDialog(QDialog):
    def __init__(self, i18n, parent=None, source=jobs.list_jobs, act=jobs.act):
        super().__init__(parent)
        self.i18n, self._source, self._act = i18n, source, act
        self._jobs: list = []
        self.resize(640, 320)

        self.table = QTableWidget(0, 3)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        head.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)

        self.note = QLabel()
        self.note.setWordWrap(True)
        self.pause_all, self.resume_all, self.cancel_all, self.close_btn = (QPushButton() for _ in range(4))
        self.pause_all.clicked.connect(lambda: self._do("pause", (jobs.PENDING, jobs.PROCESSING)))
        self.resume_all.clicked.connect(lambda: self._do("resume", (jobs.HELD,)))
        self.cancel_all.clicked.connect(self._cancel_all)
        self.close_btn.clicked.connect(self.close)

        bottom = QHBoxLayout()
        for b in (self.pause_all, self.resume_all, self.cancel_all):
            bottom.addWidget(b)
        bottom.addStretch(1)
        bottom.addWidget(self.close_btn)
        v = QVBoxLayout(self)
        v.addWidget(self.table)
        v.addWidget(self.note)
        v.addLayout(bottom)

        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)
        self.retranslate()

    def retranslate(self) -> None:
        t = self.i18n.t
        self.setWindowTitle(t("jobs"))
        self.table.setHorizontalHeaderLabels([t("col_document"), t("col_state"), ""])
        self.pause_all.setText(f"⏸ {t('jobs_pause_all')}")
        self.resume_all.setText(f"▶ {t('jobs_resume_all')}")
        self.cancel_all.setText(f"✕ {t('jobs_cancel_all')}")
        self.close_btn.setText(t("close"))
        self._shown = None                      # words changed: rebuild the rows
        self.refresh()

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()
        self._timer.start()

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def refresh(self) -> None:
        t = self.i18n.t
        found = self._source()
        self.note.setText(t("jobs_unreadable") if found is None else "" if found else t("jobs_empty"))
        if found is None:
            found = []
        self._jobs = found
        for b in (self.pause_all, self.resume_all, self.cancel_all):
            b.setEnabled(bool(found))
        if found == self._shown:
            return                              # leave the rows alone: a button must not vanish under the pointer
        self._shown = found
        self.table.setRowCount(len(found))
        for row, job in enumerate(found):
            name = QTableWidgetItem(job.title or job.ref)
            name.setToolTip(job.ref)
            state = t(f"job_state_{job.state}") if job.state in _BUTTONS else str(job.state)
            if job.state == jobs.STOPPED and job.message:
                state += f": {job.message}"
            self.table.setItem(row, 0, name)
            self.table.setItem(row, 1, QTableWidgetItem(state))
            box = QWidget()
            h = QHBoxLayout(box)
            h.setContentsMargins(4, 2, 4, 2)
            for action in _BUTTONS.get(job.state, ("cancel",)):
                b = QPushButton(f"{_ICONS[action]} {t('job_' + action)}")
                b.setProperty("act", action)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.clicked.connect(lambda _=False, a=action, j=job: self._run(a, [j]))
                h.addWidget(b)
            self.table.setCellWidget(row, 2, box)
        self.table.resizeRowsToContents()

    def confirm(self, text: str) -> bool:
        return QMessageBox.question(self, self.i18n.t("jobs"), text) == QMessageBox.StandardButton.Yes

    def _do(self, action: str, states: tuple) -> None:
        self._run(action, [j for j in self._jobs if j.state in states])

    def _cancel_all(self) -> None:
        chosen = list(self._jobs)
        if chosen and self.confirm(self.i18n.t("jobs_confirm_cancel", n=len(chosen))):
            self._run("cancel", chosen)

    def _run(self, action: str, chosen: list) -> None:
        said = [msg for ok, msg in (self._act(action, j) for j in chosen) if not ok]
        self._shown = None
        self.refresh()
        if said:
            self.note.setText(said[0])
