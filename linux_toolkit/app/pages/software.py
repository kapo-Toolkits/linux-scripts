"""The Software Center and the list of installed programs: the same cards, a different filter."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit

from ...core.application_manager import Snapshot, Status
from ..texts import t
from ..widgets import Card, Page, badge, button, clear, label, set_badge


class AppCard(Card):
    def __init__(self, page, app):
        super().__init__()
        self.page, self.app = page, app
        language = page.ctx.settings.language
        name = app.text("name", language)
        self.state = badge(t("status.checking"), "off")
        self.row(label(name, "cardTitle"), self.state, stretch_first=True)
        self.text(app.text("description", language), "muted")
        sources = page.ctx.manager.sources(app)
        hint = (t("software.via", source=sources[0].label) if sources
                else t("reason." + page.ctx.manager.unavailable_reason(app)))
        self.hint = label(hint, "muted")
        self.primary = button(t("common.install"), self._primary, primary=True)
        self.primary.setEnabled(False)
        self.details = button(t("common.details"), lambda: page.window_.details(app, self.status))
        self.details.setEnabled(False)
        for widget in (self.primary, self.details):
            widget.setAccessibleName(f"{widget.text()}: {name}")
        self.row(self.hint, self.details, self.primary, stretch_first=True)
        self.status = None

    def show_status(self, status: Status) -> None:
        self.status = status
        manager = self.page.ctx.manager
        self.details.setEnabled(True)
        if status.installed:
            text = t("status.installed_version", version=status.version) if status.version else t("status.installed")
            set_badge(self.state, text, "ok")
            can_open = manager.launch_command(self.app, status) is not None
            self.primary.setText(t("common.launch" if can_open else "common.uninstall"))
            self.primary.setEnabled(True)
            self._action = "launch" if can_open else "uninstall"
        else:
            set_badge(self.state, t("status.not_installed"), "off")
            self.primary.setText(t("common.install"))
            self.primary.setEnabled(bool(manager.sources(self.app)))
            self._action = "install"
        self.primary.setAccessibleName(f"{self.primary.text()}: {self.app.text('name', self.page.ctx.settings.language)}")

    def _primary(self):
        if self._action == "launch":
            self.page.window_.launch(self.app, self.status)
        else:
            self.page.window_.request(self._action, self.app, None, self.status)


class SoftwarePage(Page):
    key = "software"
    installed_only = False

    def __init__(self, window):
        super().__init__(window, t("nav." + self.key))
        self.cards: dict = {}
        self.statuses: dict = {}
        self.stale = True
        line = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("software.search"))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(t("software.search"))
        self.category = QComboBox()
        self.category.addItem(t("software.all"), None)
        for c in self.ctx.catalog.categories:
            self.category.addItem(c["name"][self.ctx.settings.language[:2]], c["id"])
        self.category.setAccessibleName(t("details.category"))
        self.available = QCheckBox(t("software.available_only"))
        line.addWidget(self.search, 1)
        line.addWidget(self.category)
        if not self.installed_only:
            line.addWidget(self.available)
        line.addWidget(button(t("common.refresh"), self.reload))
        self.top.addLayout(line)
        if self.installed_only:
            self.top.addWidget(label(t("installed.hint"), "muted"))
        self.count = label("", "muted")
        self.top.addWidget(self.count)
        self._typing = QTimer(self)
        self._typing.setSingleShot(True)
        self._typing.setInterval(200)
        self._typing.timeout.connect(self.refill)
        self.search.textChanged.connect(lambda _: self._typing.start())
        self.category.currentIndexChanged.connect(lambda _: self.refill())
        self.available.toggled.connect(lambda _: self.refill())

    def shown(self):
        if self.stale:
            self.reload()

    def system_changed(self):
        self.stale = True
        if self.isVisible():
            self.reload()

    def reload(self):
        self.stale = False
        manager, providers = self.ctx.manager, self.ctx.providers

        def read():
            snapshot = Snapshot(providers)
            return {i: manager.status(a, snapshot) for i, a in manager.catalog.applications.items()}

        self.count.setText(t("common.loading"))
        if not self.installed_only:
            self.refill()
        self.window_.background.run(read, self._loaded, self.window_.show_error)

    def _loaded(self, statuses):
        self.statuses = statuses
        self.refill()

    def matching(self):
        apps = self.ctx.catalog.search(self.search.text(), self.category.currentData(), self.ctx.settings.language)
        if self.installed_only:
            return [a for a in apps if a.id in self.statuses and self.statuses[a.id].installed]
        if self.available.isChecked():
            apps = [a for a in apps if self.ctx.manager.sources(a)]
        return apps

    def refill(self):
        apps = self.matching()
        clear(self.body)
        self.cards = {}
        for app in apps:
            card = AppCard(self, app)
            if app.id in self.statuses:
                card.show_status(self.statuses[app.id])
            self.cards[app.id] = card
            self.body.addWidget(card)
        if not apps:
            loading = self.installed_only and not self.statuses
            self.body.addWidget(label(t("common.loading" if loading else "common.none"), "muted"))
        self.body.addStretch(1)
        self.count.setText(t("software.count", count=len(apps)))


class InstalledPage(SoftwarePage):
    key = "installed"
    installed_only = True
