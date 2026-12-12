"""System ▸ Bluetooth: which adapter works, scan, pair, connect."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QComboBox, QInputDialog, QLineEdit, QVBoxLayout, QWidget

from ...core.errors import ToolkitError
from ...integrations import bluetooth
from ..texts import t
from ..widgets import Card, badge, button, clear, label
from .updates import fill, table

SCAN_SECONDS = 15


class BluetoothTab(QWidget):
    line = Signal(str)                      # from the bluetoothctl reader thread to the interface thread

    def __init__(self, window):
        super().__init__()
        self.setObjectName("pageBody")
        self.window_ = window
        self.stale = True
        self.session = None
        self.adapters: list = []
        self.devices: dict = {}             # address -> Device
        self.signal_strength: dict = {}
        self.pending = ""                   # the device a pairing question is about
        self.line.connect(self.on_line)
        box = QVBoxLayout(self)
        box.setSpacing(10)
        card = Card()
        card.text(t("bt.text"), "muted")
        card.row(button(t("common.refresh"), self.reload))
        box.addWidget(card)
        self.list = QVBoxLayout()
        box.addLayout(self.list)

        card = Card(t("bt.devices"))
        self.active = QComboBox()
        self.active.setAccessibleName(t("bt.active"))
        self.active_label = label(t("bt.active"), "muted", wrap=False)
        card.row(self.active_label, self.active)
        self.table = table([t("bt.col_name"), t("bt.col_type"), t("bt.col_paired"), t("bt.col_connected"), t("bt.col_signal")])
        self.table.setMinimumHeight(180)
        card.box.addWidget(self.table)
        self.scan_button = button(t("bt.scan"), self.scan, primary=True)
        self.pair_button = button(t("bt.pair"), self.pair)
        card.row(self.scan_button, self.pair_button, button(t("bt.audio"), self.audio))
        card.row(button(t("bt.connect"), self.connect_device), button(t("bt.disconnect"), self.disconnect_device),
                 button(t("bt.forget"), self.forget))
        self.status = card.text("", "muted")
        card.text(t("bt.guide"), "muted")
        box.addWidget(card)
        box.addStretch(1)
        self._active_changed()

    # ----- reading
    def shown(self):
        if self.stale:
            self.reload()

    def reload(self):
        self.stale = False
        clear(self.list)
        self.list.addWidget(label(t("common.loading"), "muted"))

        def read():
            adapters = bluetooth.adapters()
            return adapters, bluetooth.devices() if any(a.working for a in adapters) else []

        self.window_.background.run(read, self._loaded, self._failed)

    def _failed(self, error):
        clear(self.list)
        self.window_.show_error(error)

    def _loaded(self, answer):
        self.adapters, devices = answer
        clear(self.list)
        if not self.adapters:
            self.list.addWidget(label(t("bt.no_adapter"), "muted"))
        for adapter in self.adapters:
            self.list.addWidget(self._card(adapter))
        keep = self.active.currentData()
        self.active.clear()
        for adapter in self.adapters:
            if adapter.working:
                self.active.addItem(f"{adapter.name}  {adapter.address}", adapter.address)
        self.active.setCurrentIndex(max(self.active.findData(keep), 0))
        self._active_changed()
        self._show_devices(devices)

    def _active_changed(self):
        several = self.active.count() > 1
        self.active.setVisible(several)
        self.active_label.setVisible(several)
        self.scan_button.setEnabled(self.active.count() > 0)

    def _card(self, adapter) -> Card:
        card = Card()
        card.text(f"{adapter.name}  {adapter.address}".strip(), "cardTitle")
        facts = [f"Bluetooth {adapter.version}" if adapter.version else "", " ".join(adapter.features), adapter.usb]
        card.text(" · ".join(f for f in facts if f), "muted")
        state = "down" if not adapter.working else "up" if adapter.powered else "off"
        card.box.addWidget(badge(t("bt.state_" + state), {"up": "ok", "off": "warn", "down": "bad"}[state]))
        if not adapter.working:
            card.text(t("bt.failed", why=adapter.failure or "?"))
            if adapter.usb_errors:
                card.text(t("bt.usb_errors", count=adapter.usb_errors))
        else:
            card.text(t("bt.classic_le" if "LE" in adapter.features else "bt.classic_only"))
            if "SSP" not in adapter.features:
                card.text(t("bt.no_ssp"))
        if adapter.clone:
            card.text(t("bt.clone"))
        if adapter.usb_dir:
            replug = button(t("bt.replug"), lambda: self.replug(adapter))
            replug.setAccessibleName(f"{replug.text()}: {adapter.name}")
            card.row(replug)
        return card

    def load_devices(self):
        self.window_.background.run(bluetooth.devices, self._show_devices, self.window_.show_error)

    def _show_devices(self, devices):
        self.devices = {d.address: d for d in devices}
        self._render()

    def _render(self):
        keep = self.chosen(tell=False)
        rows = sorted(self.devices.values(), key=lambda d: (not d.paired, d.name.lower()))
        self.order = [d.address for d in rows]
        yes, no = t("common.yes"), t("common.no")
        fill(self.table, [(d.name, t("bt.kind_" + d.kind), yes if d.paired else no, yes if d.connected else no,
                           self.signal_strength.get(d.address, "-")) for d in rows])
        if keep in self.order:
            self.table.selectRow(self.order.index(keep))

    def chosen(self, tell: bool = True) -> str:
        row = self.table.currentRow()
        order = getattr(self, "order", [])
        if self.table.selectedItems() and 0 <= row < len(order):
            return order[row]
        if tell:
            self.status.setText(t("bt.pick"))
        return ""

    def name_of(self, address: str) -> str:
        return self.devices[address].name if address in self.devices else address or "?"

    # ----- actions
    def _do(self, action) -> bool:
        """Run `action(session)` on the one bluetoothctl session, starting it when needed."""
        try:
            if self.session is None:
                self.session = bluetooth.Session(self.line.emit)
            if self.active.currentData():
                self.session.use(self.active.currentData())
            action(self.session)
        except ToolkitError as exc:
            self.window_.show_error(exc)
            return False
        return True

    def scan(self):
        if self._do(lambda s: s.scan(True)):
            self.scan_button.setEnabled(False)
            self.status.setText(t("bt.scanning"))
            QTimer.singleShot(SCAN_SECONDS * 1000, self, self.stop_scan)

    def stop_scan(self):
        if self.session:
            self.session.scan(False)
            self.status.setText(t("bt.scan_done"))
        self.scan_button.setEnabled(self.active.count() > 0)

    def pair(self):
        address = self.chosen()
        if address:
            self.pending = address
            if self._do(lambda s: s.pair(address)):
                self.status.setText(t("bt.pairing", name=self.name_of(address)))

    def connect_device(self):
        address = self.chosen()
        if address:
            self.pending = address
            self._do(lambda s: s.connect(address))

    def disconnect_device(self):
        address = self.chosen()
        if address and self._do(lambda s: s.disconnect(address)):
            QTimer.singleShot(1500, self, self.load_devices)

    def forget(self):
        address = self.chosen()
        if address and self.window_.ask(t("system.bluetooth"), t("bt.forget_ask", name=self.name_of(address))):
            if self._do(lambda s: s.forget(address)):
                self.devices.pop(address, None)
                self._render()

    def audio(self):
        address = self.chosen()
        if not address:
            return
        name = self.name_of(address)
        self.window_.background.run(
            lambda: bluetooth.audio_output(address),
            lambda ok: self.status.setText(t("bt.audio_ok" if ok else "bt.audio_none", name=name)),
            self.window_.show_error)

    def replug(self, adapter):
        self.window_.run_plan(lambda: bluetooth.replug_plan(adapter), adapter.name)

    # ----- what bluetoothctl says
    def ask_pin(self, name: str) -> str:
        dialog = QInputDialog(self)
        dialog.setWindowTitle(t("system.bluetooth"))
        dialog.setLabelText(t("bt.enter_pin", name=name))
        dialog.setTextEchoMode(QLineEdit.EchoMode.Normal)
        dialog.setTextValue("0000")
        dialog.setOkButtonText(t("common.ok"))
        dialog.setCancelButtonText(t("common.cancel"))
        return dialog.textValue() if dialog.exec() else ""

    def on_line(self, text: str):
        event = bluetooth.parse_line(text)
        if not event or not self.session:
            return
        kind, title, name = event[0], t("system.bluetooth"), self.name_of(self.pending)
        if kind == "new":
            address, found = event[1], event[2]
            old = self.devices.get(address)
            self.devices[address] = old or bluetooth.Device(address, found or address, "other")
            self._render()
        elif kind == "chg" and event[1] in self.devices:
            self._changed(event[1], event[2], event[3])
        elif kind == "del":
            self.devices.pop(event[1], None)
            self._render()
        elif kind == "confirm":
            self.session.answer(self.window_.ask(title, t("bt.confirm_code", name=name, code=event[1])))
        elif kind == "authorize":
            self.session.answer(self.window_.ask(title, t("bt.authorize", name=name)))
        elif kind == "show_code":
            self.window_.inform(title, t("bt.type_code", name=name, code=event[1]))
        elif kind == "enter_pin":
            self.session.pin(self.ask_pin(name))
        elif kind == "result":
            _, what, ok, reason = event
            if ok:
                self.status.setText(t("bt.paired" if what == "pair" else "bt.connected", name=name))
            else:
                self.status.setText(t("bt.pair_failed" if what == "pair" else "bt.connect_failed", name=name, reason=reason))
            QTimer.singleShot(1200, self, self.load_devices)

    def _changed(self, address: str, key: str, value: str):
        d = self.devices[address]
        if key == "RSSI":
            self.signal_strength[address] = f"{value} dBm"
        elif key in ("Name", "Alias"):
            d = bluetooth.Device(address, value, d.kind, d.paired, d.connected)
        elif key == "Paired":
            d = bluetooth.Device(address, d.name, d.kind, value == "yes", d.connected)
        elif key == "Connected":
            d = bluetooth.Device(address, d.name, d.kind, d.paired, value == "yes")
        else:
            return
        self.devices[address] = d
        self._render()

    def close_session(self):
        session, self.session = self.session, None
        if session:
            session.close()
