"""The print properties window: Page, Job, and the printer driver's own settings."""
from __future__ import annotations

from PySide6.QtCore import QTime
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox, QLabel, QLineEdit, QScrollArea,
    QSpinBox, QTabWidget, QTimeEdit, QVBoxLayout, QWidget,
)

from .jobsettings import BANNERS, HOLDS, ORDERS, PAGE_SETS, JobSettings


def _scrolled(page: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(page)
    return area


class PropsDialog(QDialog):
    def __init__(self, i18n, printer: str, options, values: dict, job: JobSettings, cups: bool, parent=None):
        super().__init__(parent)
        t = self.t = i18n.t
        self.setWindowTitle(f"{t('props_title')} — {printer or '-'}")
        self.resize(480, 640)
        self.options = options
        self.combos: dict[str, QComboBox] = {}

        self.tabs = QTabWidget()
        self.tabs.addTab(_scrolled(self._page_tab()), t("tab_page"))
        self.tabs.addTab(_scrolled(self._job_tab()), t("tab_job"))
        self.tabs.addTab(_scrolled(self._driver_tab(values)), t("tab_driver"))
        self.tabs.setTabEnabled(1, cups)
        self.tabs.setTabEnabled(2, bool(options))
        self.set_job(job)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                                   | QDialogButtonBox.StandardButton.RestoreDefaults)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        reset = buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults)
        reset.setText(t("props_reset"))
        reset.clicked.connect(self.reset)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t("cancel"))
        outer = QVBoxLayout(self)
        outer.addWidget(self.tabs, 1)
        outer.addWidget(buttons)

    # ------------------------------------------------------------- tabs
    def _combo(self, prefix: str, values) -> QComboBox:
        c = QComboBox()
        for v in values:
            c.addItem(self.t(f"{prefix}_{v}"), v)
        return c

    @staticmethod
    def _mm(low: float, high: float) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(low, high)
        s.setDecimals(1)
        s.setSuffix(" mm")
        return s

    def _page_tab(self) -> QWidget:
        t = self.t
        page = QWidget()
        v = QVBoxLayout(page)

        self.custom = QGroupBox(t("custom_paper"))
        self.custom.setCheckable(True)
        self.paper_w, self.paper_h = self._mm(20, 2000), self._mm(20, 2000)
        f = QFormLayout(self.custom)
        f.addRow(t("width"), self.paper_w)
        f.addRow(t("height"), self.paper_h)

        self.margins = QGroupBox(t("own_margins"))
        self.margins.setCheckable(True)
        f = QFormLayout(self.margins)
        self.margin = {}
        for side in ("left", "top", "right", "bottom"):
            self.margin[side] = self._mm(0, 100)
            f.addRow(t("margin_" + side), self.margin[side])
        note = QLabel(t("margins_note"))
        note.setWordWrap(True)
        f.addRow(note)

        layout = QGroupBox(t("page_layout"))
        f = QFormLayout(layout)
        self.order = self._combo("order", ORDERS)
        self.page_set = self._combo("set", PAGE_SETS)
        self.reverse = QCheckBox(t("reverse"))
        f.addRow(t("page_order"), self.order)
        f.addRow(t("page_set"), self.page_set)
        f.addRow(self.reverse)

        for w in (self.custom, self.margins, layout):
            v.addWidget(w)
        v.addStretch(1)
        return page

    def _job_tab(self) -> QWidget:
        t = self.t
        page = QWidget()
        v = QVBoxLayout(page)
        control = QGroupBox(t("job_control"))
        f = QFormLayout(control)
        self.hold = self._combo("hold", HOLDS)
        self.hold_time = QTimeEdit()
        self.hold_time.setDisplayFormat("HH:mm")
        self.hold.currentIndexChanged.connect(lambda _: self.hold_time.setEnabled(self.hold.currentData() == "time"))
        self.billing = QLineEdit()
        self.billing.setMaxLength(100)
        self.priority = QSpinBox()
        self.priority.setRange(1, 100)
        f.addRow(t("scheduled"), self.hold)
        f.addRow(t("hold_time"), self.hold_time)
        f.addRow(t("billing"), self.billing)
        f.addRow(t("priority"), self.priority)
        banners = QGroupBox(t("banners"))
        f = QFormLayout(banners)
        self.banner_start = self._combo("banner", BANNERS)
        self.banner_end = self._combo("banner", BANNERS)
        f.addRow(t("banner_first"), self.banner_start)
        f.addRow(t("banner_last"), self.banner_end)
        v.addWidget(control)
        v.addWidget(banners)
        v.addStretch(1)
        return page

    def _driver_tab(self, values: dict) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        note = QLabel(self.t("driver_note"))
        note.setWordWrap(True)
        v.addWidget(note)
        forms: dict[str, QFormLayout] = {}
        for o in self.options:
            if o.group not in forms:
                box = QGroupBox((o.group or self.t("driver_other")).replace("&", "&&"))     # "Paper & Quality", not a shortcut
                forms[o.group] = QFormLayout(box)
                v.addWidget(box)
            combo = QComboBox()
            for value, label in o.choices:
                combo.addItem(label, value)
            idx = combo.findData(values.get(o.key, o.default))
            combo.setCurrentIndex(idx if idx >= 0 else combo.findData(o.default))
            self.combos[o.key] = combo
            forms[o.group].addRow(o.label.replace("&", "&&"), combo)
        v.addStretch(1)
        return page

    # ------------------------------------------------------------- values
    def set_job(self, s: JobSettings) -> None:
        self.custom.setChecked(s.custom_paper)
        self.paper_w.setValue(s.paper_w)
        self.paper_h.setValue(s.paper_h)
        self.margins.setChecked(s.own_margins)
        for side, spin in self.margin.items():
            spin.setValue(getattr(s, "margin_" + side))
        for combo, value in ((self.order, s.order), (self.page_set, s.page_set), (self.hold, s.hold),
                             (self.banner_start, s.banner_start), (self.banner_end, s.banner_end)):
            combo.setCurrentIndex(combo.findData(value))
        self.reverse.setChecked(s.reverse)
        self.hold_time.setTime(QTime.fromString(s.hold_time, "HH:mm"))
        self.hold_time.setEnabled(s.hold == "time")
        self.billing.setText(s.billing)
        self.priority.setValue(s.priority)

    def job(self) -> JobSettings:
        data = dict(custom_paper=self.custom.isChecked(), paper_w=self.paper_w.value(), paper_h=self.paper_h.value(),
                    own_margins=self.margins.isChecked(), order=self.order.currentData(), page_set=self.page_set.currentData(),
                    reverse=self.reverse.isChecked(), hold=self.hold.currentData(),
                    hold_time=self.hold_time.time().toString("HH:mm"), billing=self.billing.text(), priority=self.priority.value(),
                    banner_start=self.banner_start.currentData(), banner_end=self.banner_end.currentData())
        data.update({"margin_" + side: spin.value() for side, spin in self.margin.items()})
        return JobSettings.from_dict(data)

    def reset(self) -> None:
        self.set_job(JobSettings())
        for o in self.options:
            c = self.combos[o.key]
            c.setCurrentIndex(c.findData(o.default))

    def values(self) -> dict:
        """The driver settings that differ from the driver's defaults."""
        return {o.key: self.combos[o.key].currentData() for o in self.options
                if self.combos[o.key].currentData() != o.default}
