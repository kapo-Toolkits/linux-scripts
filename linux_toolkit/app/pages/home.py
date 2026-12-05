from __future__ import annotations

from ...core.application_manager import Snapshot
from ..texts import t
from ..widgets import Card, Page, button


class HomePage(Page):
    key = "home"

    def __init__(self, window):
        super().__init__(window, t("home.welcome"))
        system = self.ctx.system
        card = Card(t("home.system"))
        card.text(f"{system.name}  ·  {system.arch}")
        card.text(t("home.sources", list=", ".join(system.managers) or t("system.unknown")), "muted")
        self.body.addWidget(card)

        card = Card(t("home.catalog"))
        apps = self.ctx.catalog.applications.values()
        here = sum(1 for a in apps if self.ctx.manager.sources(a))
        card.text(t("home.catalog_text", total=len(apps), here=here))
        self.installed = card.text(t("common.loading"), "muted")
        card.row(button(t("home.browse"), lambda: window.open_page("software"), primary=True))
        self.body.addWidget(card)

        card = Card(t("home.gis"))
        card.row(button(t("home.open_gis"), lambda: window.open_page("gis")))
        self.body.addWidget(card)

        card = Card(t("home.printing"))
        card.text(t("print.text"), "muted")
        card.row(button(t("print.open"), window.open_printhub))
        self.body.addWidget(card)
        self.body.addStretch(1)
        self.stale = True

    def shown(self):
        if self.stale:
            self.stale = False
            manager, providers = self.ctx.manager, self.ctx.providers

            def count():
                snapshot = Snapshot(providers)
                return sum(manager.status(a, snapshot).installed for a in manager.catalog.applications.values())

            self.window_.background.run(count, lambda n: self.installed.setText(t("home.installed_text", count=n)),
                                        self.window_.show_error)

    def system_changed(self):
        self.stale = True
        if self.isVisible():
            self.shown()
