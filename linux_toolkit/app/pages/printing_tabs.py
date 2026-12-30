"""System ▸ Printing: add a printer, and share it with phones."""
from __future__ import annotations

import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from ...integrations import aur_driver, printer_setup
from ..texts import error_text, t
from ..widgets import Card, badge, button, label, set_badge


def _combo(name: str) -> QComboBox:
    widget = QComboBox()
    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    widget.setMinimumContentsLength(18)
    widget.setAccessibleName(name)
    return widget


def _tab() -> tuple:
    widget = QWidget()
    widget.setObjectName("pageBody")
    box = QVBoxLayout(widget)
    box.setSpacing(10)
    return widget, box


class DebDialog(QDialog):
    """What the downloaded driver contains and would run; installing is still confirmed afterwards."""

    def __init__(self, report, model: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("printer.deb_title"))
        self.resize(700, 540)
        box = QVBoxLayout(self)
        key = "printer.deb_model_ok" if report.mentions_model else "printer.deb_model_no"
        verdict = badge(t(key, name=model), "ok" if report.mentions_model else "warn")
        verdict.setWordWrap(True)
        box.addWidget(verdict)
        self.view = QPlainTextEdit(report.text)
        self.view.setReadOnly(True)
        self.view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.view.setTabChangesFocus(True)
        box.addWidget(self.view)
        line = QHBoxLayout()
        line.addStretch(1)
        self.cancel = button(t("common.cancel"), self.reject)
        self.cancel.setDefault(True)
        self.install = button(t("common.install"), self.accept, primary=True)
        line.addWidget(self.cancel)
        line.addWidget(self.install)
        box.addLayout(line)


class AddPrinterTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("pageBody")
        self.window_ = window
        self.ctx = window.ctx
        self.stale = True
        self.working = False
        self.setup = printer_setup.Setup()
        self.found: list = []
        box = QVBoxLayout(self)
        box.setSpacing(8)
        self.problem = label("", "muted")
        self.problem.hide()
        box.addWidget(self.problem)
        self.cups = button(t("print.install"), self.install_cups, primary=True)
        self.cups.hide()
        box.addWidget(self.cups)

        card = Card(t("printer.step_find"))
        self.devices = _combo(t("printer.step_find"))
        self.detect = button(t("printer.detect"), self.find_printers)
        card.row(self.devices, self.detect, stretch_first=True)
        box.addWidget(card)

        card = Card(t("printer.step_driver"))
        self.driver = _combo(t("printer.step_driver"))
        self.search = button(t("printer.find_driver"), self.find_drivers)
        card.row(self.driver, self.search, stretch_first=True)
        self.packages = button(t("printer.packages"), self.install_packages)
        self.web = button(t("printer.web"), self.open_vendor)
        card.row(self.packages, self.web)
        self.deb = button(t("printer.deb"), self.choose_deb)
        card.row(self.deb)
        box.addWidget(card)

        card = Card(t("printer.step_add"))
        self.name = QLineEdit()
        self.name.setAccessibleName(t("printer.name"))
        card.row(label(t("printer.name"), wrap=False), self.name)
        self.add = button(t("printer.add"), lambda: self.add_printer(self.driver.currentData() or ""), primary=True)
        self.driverless = button(t("printer.driverless"), lambda: self.add_printer("everywhere"))
        card.row(self.add, self.driverless)
        box.addWidget(card)

        card = Card(t("printer.step_test"))
        self.queue = _combo(t("printer.queue"))
        self.test = button(t("printer.test"), self.print_test)
        card.row(self.queue, self.test, stretch_first=True)
        box.addWidget(card)
        box.addWidget(label(t("printer.guide"), "muted"))
        box.addStretch(1)
        self.devices.currentIndexChanged.connect(lambda *_: self._device_changed())
        self.driver.currentIndexChanged.connect(lambda *_: self._buttons())
        self.name.textChanged.connect(lambda *_: self._buttons())
        self._buttons()

    def shown(self):
        if self.stale:
            first = not self.found
            self.reload()
            if first:
                self.find_printers()

    def reload(self):
        self.stale = False
        self.window_.background.run(printer_setup.setup, self._loaded, self.window_.show_error)

    def _loaded(self, setup):
        self.setup = setup
        chosen = self.queue.currentData()
        self.queue.clear()
        for name in setup.queues:
            self.queue.addItem(name, name)
        self.queue.setCurrentIndex(max(self.queue.findData(chosen), 0) if setup.queues else -1)
        if setup.missing:
            self._say(t("printer.missing", list=", ".join(setup.missing)))
        self.cups.setVisible(bool(setup.missing))
        self._buttons()

    def install_cups(self):
        self.window_.run_plan(lambda: printer_setup.cups_plan(self.ctx.system, self.ctx.providers), "CUPS")

    def _say(self, text: str):
        self.problem.setText(text)
        self.problem.setVisible(bool(text))

    def device(self):
        index = self.devices.currentData()
        return self.found[index] if index is not None and 0 <= index < len(self.found) else None

    def _busy(self, work, done, message: str):
        """One question to CUPS at a time; its failure is written on the tab."""
        self.working = True
        self._say(message)
        self._buttons()

        def finished(result):
            self.working = False
            self._say("")
            done(result)
            self._buttons()

        def failed(error):
            self.working = False
            self._say(error_text(error))
            self._buttons()

        self.window_.background.run(work, finished, failed)

    def find_printers(self):
        if not self.working:
            self._busy(printer_setup.detect, self._found, t("printer.detecting"))

    def _found(self, found):
        self.found = found
        self.devices.clear()
        for index, device in enumerate(found):
            kind = t("printer.usb" if device.kind == "usb" else "printer.network")
            self.devices.addItem(f"{device.make} {device.model} · {kind}".strip(), index)
        if not found:
            self._say(t("printer.none"))

    def _device_changed(self):
        self.driver.clear()
        device = self.device()
        self.name.setText(printer_setup.suggest_name(device.model, self.setup.queues) if device else "")
        self._buttons()

    def _buttons(self):
        device = self.device()
        free = not self.working
        apt = self.ctx.system.native == "apt"
        aur = self.ctx.system.native == "pacman" and not self.ctx.system.immutable
        self.detect.setEnabled(free)
        self.search.setEnabled(free and bool(device))
        self.packages.setEnabled(free and bool(device) and (apt or aur))
        self.deb.setEnabled(free and bool(device) and apt)
        self.web.setEnabled(bool(device))
        self.add.setEnabled(free and bool(device) and bool(self.driver.currentData()) and bool(self.name.text().strip()))
        self.driverless.setEnabled(free and bool(device) and device.kind == "network" and bool(self.name.text().strip()))
        self.test.setEnabled(bool(self.queue.currentData()))
        self.packages.setToolTip("" if apt or aur else t("error.apt_only"))
        self.deb.setToolTip("" if apt else t("error.apt_only"))

    def find_drivers(self):
        device = self.device()
        if not device:
            return

        def done(hits):
            if self.device() != device:                       # another printer was chosen meanwhile
                return
            self.driver.clear()
            for name, description in hits:
                self.driver.addItem(description or name, name)
            self._say("" if hits else t("printer.no_driver", name=device.model))

        self._busy(lambda: printer_setup.drivers(device.make, device.model), done, t("printer.searching"))

    def install_packages(self):
        device = self.device()
        if device and self.ctx.system.native == "pacman":
            self.find_aur_driver(device)
        elif device:
            self.window_.run_plan(lambda: printer_setup.packages_plan(device.make, self.ctx.system, self.ctx.providers),
                                  t("printer.packages"))

    def pick_package(self, found: list) -> str:
        """The user chooses: a package from the AUR is made by its users, not by the distribution."""
        rows = [f"{name}  —  {about}" if about else name for name, about in found]
        row, ok = QInputDialog.getItem(self, t("printer.packages"), t("printer.aur_pick"), rows, 0, False)
        return found[rows.index(row)][0] if ok else ""

    def find_aur_driver(self, device):
        def done(found):
            if self.device() != device:
                return
            if not found:
                self._say(t("printer.no_aur", name=device.model))
                return
            package = self.pick_package(found)
            if package:
                self.window_.run_plan(lambda: aur_driver.plan(package), package)

        self._busy(lambda: aur_driver.search(device.make, device.model), done, t("printer.searching"))

    def open_vendor(self):
        device = self.device()
        if device:
            QDesktopServices.openUrl(QUrl(printer_setup.vendor_url(device.make, device.model)))

    def pick_file(self) -> str:
        return QFileDialog.getOpenFileName(self, t("printer.deb"), os.path.expanduser("~/Downloads"), "*.deb")[0]

    def review(self, report, model) -> bool:
        return DebDialog(report, model, self).exec() == QDialog.DialogCode.Accepted

    def choose_deb(self):
        device = self.device()
        path = self.pick_file() if device else ""
        if not path:
            return

        def done(report):
            if self.review(report, device.model):
                self.window_.run_plan(lambda: printer_setup.deb_plan(report, self.ctx.system), t("printer.deb_title"))

        self._busy(lambda: printer_setup.inspect_deb(path, device.model), done, t("printer.reading"))

    def add_printer(self, driver: str):
        device = self.device()
        name = self.name.text().strip()
        if device:
            self.window_.run_plan(lambda: printer_setup.add_plan(device.uri, name, driver), name)

    def print_test(self):
        name = self.queue.currentData()
        if name:
            self.window_.run_plan(lambda: printer_setup.test_plan(name), name)


class PhonesTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("pageBody")
        self.window_ = window
        self.stale = True
        box = QVBoxLayout(self)
        box.setSpacing(8)
        card = Card(t("phone.title"))
        self.queue = _combo(t("printer.queue"))
        self.check = button(t("phone.check"), self.read_state)
        card.row(self.queue, self.check, stretch_first=True)
        self.share = button(t("phone.share"), lambda: self.change(True), primary=True)
        self.unshare = button(t("phone.unshare"), lambda: self.change(False))
        card.row(self.share, self.unshare)
        self.badges = [badge("", "off") for _ in range(3)]
        for widget in self.badges:
            widget.hide()
            card.row(widget)
        self.address_title = label(t("phone.addresses"), "muted")
        card.box.addWidget(self.address_title)
        self.addresses = QPlainTextEdit()
        self.addresses.setReadOnly(True)
        self.addresses.setMaximumHeight(80)
        self.addresses.setTabChangesFocus(True)
        self.addresses.setAccessibleName(t("phone.addresses"))
        card.box.addWidget(self.addresses)
        box.addWidget(card)
        box.addWidget(label(t("phone.how"), "muted"))
        box.addStretch(1)
        self.queue.currentIndexChanged.connect(lambda *_: self._forget())
        self._forget()

    def shown(self):
        if self.stale:
            self.reload()

    def reload(self):
        self.stale = False
        self.window_.background.run(printer_setup.queues, self._queues, self.window_.show_error)

    def _queues(self, names):
        chosen = self.queue.currentData()
        self.queue.clear()
        for name in names:
            self.queue.addItem(name, name)
        self.queue.setCurrentIndex(max(self.queue.findData(chosen), 0) if names else -1)
        self._forget()

    def _forget(self):
        """What was read belongs to one printer at one moment."""
        for widget in (*self.badges, self.address_title, self.addresses):
            widget.hide()
        for widget in (self.check, self.share, self.unshare):
            widget.setEnabled(bool(self.queue.currentData()))

    def read_state(self):
        name = self.queue.currentData()
        if name:
            self.window_.background.run(lambda: printer_setup.phone_state(name), self._state, self.window_.show_error)

    def _state(self, state):
        if state.queue != self.queue.currentData():
            return
        for widget, key, value in zip(self.badges, ("phone.queue_shared", "phone.server", "phone.discovery"),
                                      (state.shared, state.server, state.discovery)):
            set_badge(widget, t(key, value=t("common.yes" if value else "common.no")), "ok" if value else "off")
            widget.show()
        self.addresses.setPlainText("\n".join(state.addresses))
        self.address_title.show()
        self.addresses.show()

    def change(self, on: bool):
        name = self.queue.currentData()
        if name:
            self.window_.run_plan(lambda: printer_setup.share_plan(name, on), name)
