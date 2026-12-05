from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout

from ..texts import t
from ..widgets import Card, Page, button, clear, label


class GisPage(Page):
    key = "gis"

    def __init__(self, window):
        super().__init__(window, t("nav.gis"))
        self.stale = True
        self.installations: list = []
        card = Card(t("gis.installations"))
        self.found = QVBoxLayout()
        card.box.addLayout(self.found)
        card.row(button(t("common.refresh"), self.reload))
        self.body.addWidget(card)
        card = Card(t("gis.methods"))
        self.methods = QVBoxLayout()
        card.box.addLayout(self.methods)
        self.body.addWidget(card)
        card = Card(t("tool.qgis-installer"))
        card.text(t("gis.advanced_text"), "muted")
        card.row(button(t("gis.advanced"), lambda: window.open_tool("qgis-installer")))
        self.body.addWidget(card)
        card = Card(t("gis.software"))
        card.row(button(t("gis.software_button"), lambda: window.show_category("gis")))
        self.body.addWidget(card)
        self.body.addStretch(1)

    def shown(self):
        if self.stale:
            self.reload()

    def system_changed(self):
        self.stale = True
        if self.isVisible():
            self.reload()

    def reload(self):
        self.stale = False
        qgis = self.ctx.qgis
        for layout in (self.found, self.methods):
            clear(layout)
            layout.addWidget(label(t("common.loading"), "muted"))
        self.window_.background.run(lambda: (qgis.installations(), qgis.methods()), self._loaded, self._failed)

    def _failed(self, error):
        clear(self.found)
        clear(self.methods)
        self.window_.show_error(error)

    def _method_name(self, method):
        if method.channel:
            return t("gis.official_" + method.channel)
        return self.ctx.catalog.get(method.id).text("name", self.ctx.settings.language)

    def _loaded(self, answer):
        self.installations, methods = answer
        qgis = self.ctx.qgis
        clear(self.found)
        clear(self.methods)
        for item in self.installations:
            row = Card()
            open_ = button(t("common.launch"), lambda i=item: self.window_.act(lambda: qgis.launch(i), "QGIS"), primary=True)
            open_.setEnabled(item.launchable)
            remove = button(t("common.uninstall"), lambda i=item: self.window_.run_plan(lambda: qgis.uninstall_plan(i), "QGIS " + i.version))
            row.row(label(t("gis.row", version=item.version.split(":", 1)[-1], kind=item.id)), open_, remove, stretch_first=True)
            self.found.addWidget(row)
        if not self.installations:
            self.found.addWidget(label(t("gis.none"), "muted"))
        for method in methods:
            row = Card()
            name = self._method_name(method)
            row.row(label(name), button(t("common.install"), lambda m=method, n=name: self.window_.run_plan(lambda: qgis.install_plan(m), n)),
                    stretch_first=True)
            self.methods.addWidget(row)
        if not methods:
            self.methods.addWidget(label(t("gis.no_method"), "muted"))
