"""System ▸ USB drives: eject safely."""
from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...integrations import usb
from ..texts import t
from ..widgets import Card, badge, button, clear, label


class UsbTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("pageBody")
        self.window_ = window
        self.stale = True
        box = QVBoxLayout(self)
        box.setSpacing(10)
        card = Card()
        card.text(t("usb.text"), "muted")
        card.row(button(t("common.refresh"), self.reload))
        box.addWidget(card)
        self.list = QVBoxLayout()
        box.addLayout(self.list)
        box.addStretch(1)

    def shown(self):
        if self.stale:
            self.reload()

    def reload(self):
        self.stale = False
        clear(self.list)
        self.list.addWidget(label(t("common.loading"), "muted"))
        self.window_.background.run(usb.disks, self._loaded, self._failed)

    def _failed(self, error):
        clear(self.list)
        self.window_.show_error(error)

    def _loaded(self, disks):
        clear(self.list)
        if not disks:
            self.list.addWidget(label(t("usb.none"), "muted"))
        for disk in disks:
            self.list.addWidget(self._card(disk))

    def _card(self, disk) -> Card:
        name = disk.label or t("usb.drive")
        card = Card()
        card.text(f"{name}  ({disk.path}, {disk.size})", "cardTitle")
        for device, mounts in disk.parts:
            card.text(f"{device}: {', '.join(mounts) or t('usb.not_mounted')}", "muted")
        if disk.system:
            card.box.addWidget(badge(t("usb.system"), "warn"))
        eject = button(t("usb.eject"), lambda: self.eject(disk), primary=True)
        eject.setEnabled(not disk.system)
        eject.setAccessibleName(f"{eject.text()}: {name}")
        who = button(t("usb.who"), lambda: self.who(disk))
        who.setEnabled(bool(disk.mounts))
        who.setAccessibleName(f"{who.text()}: {name}")
        card.row(eject, who)
        return card

    def eject(self, disk):
        self.window_.run_plan(lambda: usb.eject_plan(disk.path), f"{disk.label or t('usb.drive')} ({disk.path})")

    def who(self, disk, limit: int = 12):
        def show(rows):
            lines = [t("usb.process", name=name, pid=pid, user=user, path=path)
                     for pid, name, user, _how, path in rows[:limit]]
            if len(rows) > limit:
                lines.append(t("usb.more", count=len(rows) - limit))
            self.window_.inform(disk.path, "\n".join(lines) or t("usb.nobody"))

        self.window_.background.run(lambda: usb.blockers(disk), show, self.window_.show_error)
