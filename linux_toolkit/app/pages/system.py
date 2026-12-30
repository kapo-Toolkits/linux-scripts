from __future__ import annotations

from PySide6.QtWidgets import QFormLayout, QTabWidget, QVBoxLayout, QWidget

from ...integrations import printer_setup, printhub, system_tools
from ..texts import t
from ..widgets import Card, Page, badge, button, clear, label
from .autostart_tab import AutostartTab
from .bluetooth_tab import BluetoothTab
from .hotspot_tab import HotspotTab
from .printing_tabs import AddPrinterTab, PhonesTab
from .shortcuts_tab import ShortcutsTab
from .usb_tab import UsbTab

_STATE = {"idle": "ok", "printing": "warn", "disabled": "bad", "unknown": "off"}


def _tab():
    widget = QWidget()
    widget.setObjectName("pageBody")
    box = QVBoxLayout(widget)
    box.setSpacing(10)
    return widget, box


class SystemPage(Page):
    key = "system"

    def __init__(self, window):
        super().__init__(window, t("nav.system"))
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs)
        system = self.ctx.system
        unknown = t("system.unknown")

        widget, box = _tab()
        form = QFormLayout()
        for key, value in (("distribution", system.name), ("family", system.family), ("arch", system.arch),
                           ("desktop", system.desktop), ("session", system.session), ("native", system.native),
                           ("managers", ", ".join(system.managers))):
            form.addRow(t("system." + key), label(value or unknown))
        box.addLayout(form)
        if system.immutable:
            box.addWidget(badge(t("system.immutable"), "warn"))
        box.addStretch(1)
        self.tabs.addTab(widget, t("system.info"))

        self.printing = QTabWidget()
        widget, box = _tab()
        card = Card("PrintHub")
        card.text(t("print.text"), "muted")
        card.row(button(t("print.open"), window.open_printhub, primary=True),
                 button(t("print.setup"), lambda: self.printing.setCurrentWidget(self.add_printer)),
                 button(t("common.refresh"), self.reload))
        box.addWidget(card)
        self.printers = QVBoxLayout()
        box.addLayout(self.printers)
        box.addStretch(1)
        self.printing.addTab(widget, t("print.printers"))
        self.add_printer = AddPrinterTab(window)
        self.printing.addTab(self.add_printer, t("print.add"))
        self.phones = PhonesTab(window)
        self.printing.addTab(self.phones, t("print.phones"))
        self.printing.currentChanged.connect(lambda *_: self._tab_shown())
        self.tabs.addTab(self.printing, t("system.printing"))

        self.hotspot = HotspotTab(window)
        self.tabs.addTab(self.hotspot, t("system.hotspot"))
        self.bluetooth = BluetoothTab(window)
        self.tabs.addTab(self.bluetooth, t("system.bluetooth"))
        self.autostart = AutostartTab(window)
        self.tabs.addTab(self.autostart, t("system.autostart"))
        self.usb = UsbTab(window)
        self.tabs.addTab(self.usb, t("system.usb"))
        self.shortcuts = ShortcutsTab(window)
        self.tabs.addTab(self.shortcuts, t("system.shortcuts"))

        widget, box = _tab()
        box.addWidget(label(t("tool.note"), "muted"))
        for tool in system_tools.TOOLS:
            card = Card()
            open_ = button(t("common.launch"), lambda i=tool.id: window.open_tool(i))
            open_.setEnabled(system_tools.launch_command(tool) is not None)
            open_.setAccessibleName(f"{open_.text()}: {t('tool.' + tool.id)}")
            card.row(label(t("tool." + tool.id)), open_, stretch_first=True)
            box.addWidget(card)
        box.addStretch(1)
        self.tabs.addTab(widget, t("system.tools"))
        if not system.is_linux:                   # these talk to NetworkManager, BlueZ and UDisks
            for widget in (self.hotspot, self.bluetooth, self.usb):
                self.tabs.setTabVisible(self.tabs.indexOf(widget), False)
        self.stale = True
        self.tabs.currentChanged.connect(lambda *_: self._tab_shown())

    def fix_cups(self, install: bool):
        """The exact commands are shown first; nothing runs without a yes."""
        self.window_.run_plan(lambda: printer_setup.cups_plan(self.ctx.system, self.ctx.providers, install=install), "CUPS")

    def _tab_shown(self):
        current = self.tabs.currentWidget()
        if current is self.printing:
            current = self.printing.currentWidget()
        if current in (self.add_printer, self.phones, self.hotspot, self.bluetooth, self.autostart, self.usb, self.shortcuts):
            current.shown()

    def shown(self):
        if self.stale:
            self.reload()
        self._tab_shown()

    def system_changed(self):
        # drives, adapters, installed programs and the printing system may differ now
        self.stale = True
        for tab in (self.add_printer, self.phones, self.hotspot, self.bluetooth, self.usb, self.shortcuts):
            tab.stale = True
        if self.window_.current is self:
            self.shown()

    def reload(self):
        self.stale = False
        clear(self.printers)
        self.printers.addWidget(label(t("common.loading"), "muted"))
        self.window_.background.run(printhub.printers, self._loaded, self.window_.show_error)

    def _loaded(self, report):
        clear(self.printers)
        if report.problem:
            self.printers.addWidget(badge(t("print." + report.problem), "warn"))
            install = report.problem == "no_cups"
            fix = button(t("print.install" if install else "print.start"), lambda: self.fix_cups(install), primary=True)
            fix.setObjectName("cupsButton")
            self.printers.addWidget(fix)
        elif not report.printers:
            self.printers.addWidget(label(t("print.no_printers"), "muted"))
        for printer in report.printers:
            card = Card()
            name = printer.name + (f"  ({t('print.default')})" if printer.default else "")
            card.row(label(name, "cardTitle"), badge(t("print." + printer.state), _STATE[printer.state]), stretch_first=True)
            card.text(printer.detail, "muted")
            self.printers.addWidget(card)
