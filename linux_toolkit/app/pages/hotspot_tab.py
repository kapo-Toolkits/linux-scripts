"""System ▸ Wi-Fi hotspot."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ...core.errors import ToolkitError
from ...integrations import hotspot
from ..texts import t
from ..widgets import badge, button, label, set_badge
from .updates import fill, table


class QrDialog(QDialog):
    def __init__(self, matrix: list, ssid: str, parent=None, cell: int = 8, quiet: int = 4):
        super().__init__(parent)
        self.setWindowTitle(t("hotspot.qr"))
        side = (len(matrix) + 2 * quiet) * cell
        self.picture = QPixmap(side, side)
        self.picture.fill(QColor("white"))                    # black on white in either theme, or phones cannot read it
        painter = QPainter(self.picture)
        for y, row in enumerate(matrix):
            for x, dark in enumerate(row):
                if dark:
                    painter.fillRect((x + quiet) * cell, (y + quiet) * cell, cell, cell, QColor("black"))
        painter.end()
        box = QVBoxLayout(self)
        view = label(wrap=False)
        view.setPixmap(self.picture)
        view.setAccessibleName(t("hotspot.qr"))
        box.addWidget(view, 0, Qt.AlignmentFlag.AlignCenter)
        hint = label(t("hotspot.qr_hint", name=ssid))
        hint.setMaximumWidth(side)
        box.addWidget(hint)
        box.addWidget(button(t("common.close"), self.reject), 0, Qt.AlignmentFlag.AlignRight)


class HotspotTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("pageBody")
        self.window_ = window
        self.status = hotspot.Status()
        self.stale = True
        self.polling = False
        box = QVBoxLayout(self)
        box.setSpacing(8)
        line = QHBoxLayout()
        self.state = badge("", "off")
        line.addWidget(self.state)
        line.addStretch(1)
        line.addWidget(button(t("common.refresh"), self.reload))
        box.addLayout(line)
        self.problem = label("", "muted")
        box.addWidget(self.problem)

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.adapter, self.uplink = QComboBox(), QComboBox()
        self.ssid, self.password = QLineEdit("MyHotspot"), QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.channel = QComboBox()
        for number in range(1, 12):
            self.channel.addItem(str(number), number)
        for combo in (self.adapter, self.uplink):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(20)
        for text, widget in (("hotspot.adapter", self.adapter), ("hotspot.uplink", self.uplink),
                             ("hotspot.ssid", self.ssid), ("hotspot.password", self.password),
                             ("hotspot.channel", self.channel)):
            widget.setAccessibleName(t(text))
            form.addRow(label(t(text), wrap=False), widget)
        box.addLayout(form)
        self.show_password = QCheckBox(t("hotspot.show"))
        self.show_password.toggled.connect(lambda on: self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        box.addWidget(self.show_password)
        self.boot = QCheckBox(t("hotspot.boot"))
        self.boot.toggled.connect(lambda *_: self._buttons())
        box.addWidget(self.boot)
        self.adapter.currentIndexChanged.connect(lambda *_: self._fill_uplinks())

        line = QHBoxLayout()
        self.save = button(t("hotspot.save"), self.save_profile, primary=True)
        self.start = button(t("hotspot.start"), lambda: self._run(lambda: hotspot.switch_plan(True)))
        self.stop = button(t("hotspot.stop"), lambda: self._run(lambda: hotspot.switch_plan(False)))
        self.code = button(t("hotspot.qr"), self.show_qr)
        for widget in (self.save, self.start, self.stop, self.code):
            line.addWidget(widget)
        line.addStretch(1)
        box.addLayout(line)
        self.apply_boot = button(t("hotspot.apply_boot"), self.change_boot)
        box.addWidget(self.apply_boot, 0, Qt.AlignmentFlag.AlignLeft)
        box.addWidget(label(t("hotspot.note"), "muted"))

        self.clients_title = label("", "sectionTitle")
        box.addWidget(self.clients_title)
        self.clients = table([t("hotspot.col_name"), t("hotspot.col_ip"), t("hotspot.col_mac"),
                              t("hotspot.col_signal"), t("hotspot.col_time"), t("hotspot.col_data")])
        self.clients.setMinimumHeight(150)
        box.addWidget(self.clients)
        self.timer = QTimer(self)
        self.timer.setInterval(3000)
        self.timer.timeout.connect(self.poll)
        self._apply(hotspot.Status())
        set_badge(self.state, t("common.loading"), "off")

    def shown(self):
        if self.stale:
            self.reload()

    def reload(self):
        self.stale = False
        self.timer.start()
        self.window_.background.run(hotspot.status, self._apply, self.window_.show_error)

    def _apply(self, status):
        first = not self.status.adapters
        chosen = self.adapter.currentData() or status.adapter
        wanted = status.uplink if first else self.uplink.currentData()
        saved_changed = status.profile != self.status.profile
        self.status = status
        self.adapter.blockSignals(True)
        self.adapter.clear()
        for found in status.adapters:
            text = t("hotspot.ap_yes" if found.get("ap") else "hotspot.ap_no" if found.get("ap") is False
                     else "hotspot.ap_unknown")
            self.adapter.addItem(f"{found['dev']} — {found.get('model') or found.get('driver') or 'Wi-Fi'} · {text}",
                                 found["dev"])
        self.adapter.setCurrentIndex(max(self.adapter.findData(chosen), 0) if status.adapters else -1)
        self.adapter.blockSignals(False)
        self._fill_uplinks(wanted)
        if status.profile and saved_changed:                  # never overwrite what is being typed otherwise
            self.ssid.setText(status.profile.ssid)
            self.password.setText(status.profile.password)
            self.channel.setCurrentIndex(max(self.channel.findData(status.profile.channel), 0))
            self.boot.setChecked(status.profile.autostart)
        if status.missing:
            self.problem.setText(t("hotspot.missing", list=", ".join(status.missing)))
        else:
            self.problem.setText("" if status.adapters else t("hotspot.no_adapter"))
        self.problem.setVisible(bool(self.problem.text()) and not self.stale)
        self._show_live((status.active, None if status.active else []))
        if status.active:
            self.poll()

    def _fill_uplinks(self, wanted=None):
        wanted = self.uplink.currentData() if wanted is None else wanted
        adapter = self.adapter.currentData()
        self.uplink.clear()
        self.uplink.addItem(t("hotspot.uplink_auto"), "")
        for found in self.status.uplinks:
            if found["dev"] != adapter:                       # the hotspot's own adapter cannot be what it shares
                self.uplink.addItem(f"{found['dev']} — {found['connection']}", found["dev"])
        self.uplink.setCurrentIndex(max(self.uplink.findData(wanted or ""), 0))
        self._buttons()

    def _buttons(self):
        status = self.status
        found = next((a for a in status.adapters if a["dev"] == self.adapter.currentData()), None)
        self.save.setEnabled(bool(found) and found.get("ap") is not False)
        self.start.setEnabled(bool(status.profile) and not status.active)
        self.stop.setEnabled(status.active)
        self.apply_boot.setVisible(bool(status.profile) and self.boot.isChecked() != status.profile.autostart)

    def _show_live(self, answer):
        self.polling = False
        active, clients = answer
        if active != self.status.active:
            self.status = replace(self.status, active=active)
        set_badge(self.state, t("hotspot.on" if active else "hotspot.off"), "ok" if active else "off")
        if clients is not None:
            fill(self.clients, [hotspot.describe(c) for c in clients])
            title = t("hotspot.clients", count=len(clients)) if active else t("hotspot.clients_off")
            self.clients_title.setText(title)
        self._buttons()

    def poll(self):
        if self.polling or not self.isVisible() or not self.status.active or not self.status.adapters:
            return
        self.polling = True
        adapter = self.status.profile.adapter if self.status.profile else self.status.adapter

        def failed(error):
            self.polling = False
            self.timer.stop()                                 # one message, not one every three seconds
            self.window_.show_error(error)

        self.window_.background.run(lambda: hotspot.live(adapter or self.status.adapter), self._show_live, failed)

    def _run(self, make):
        self.window_.run_plan(make, hotspot.NAME)

    def save_profile(self):
        values = (self.adapter.currentData() or "", self.ssid.text().strip(), self.password.text(),
                  self.channel.currentData(), self.boot.isChecked(), self.uplink.currentData() or "")
        self._run(lambda: hotspot.save_plan(*values))

    def change_boot(self):
        on = self.boot.isChecked()
        self._run(lambda: hotspot.autostart_plan(on))

    def show_qr(self):
        ssid = self.ssid.text().strip()
        try:
            matrix = hotspot.qr(ssid, self.password.text())
        except ToolkitError as exc:
            self.window_.show_error(exc)
        else:
            self.qr_dialog(matrix, ssid)

    def qr_dialog(self, matrix, ssid):
        QrDialog(matrix, ssid, self).exec()
