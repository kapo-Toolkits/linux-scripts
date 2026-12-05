from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QFormLayout

from ...core import paths
from ...core.settings import LANGUAGES, THEMES
from ..i18n import NAMES
from ..texts import t
from ..widgets import Card, Page, button
from .update_card import UpdateCard


class SettingsPage(Page):
    key = "settings"

    def __init__(self, window):
        super().__init__(window, t("nav.settings"))
        card = Card(t("settings.appearance"))
        form = QFormLayout()
        self.theme = QComboBox()
        for value in THEMES:
            self.theme.addItem(t("settings.theme_" + value), value)
        self.theme.setCurrentIndex(self.theme.findData(self.ctx.settings["theme"]))
        self.theme.currentIndexChanged.connect(lambda _: window.set_theme(self.theme.currentData()))
        self.language = QComboBox()
        for value in LANGUAGES:
            self.language.addItem(NAMES[value], value)
        self.language.setCurrentIndex(self.language.findData(self.ctx.settings.language))
        self.language.currentIndexChanged.connect(lambda _: window.set_language(self.language.currentData()))
        form.addRow(t("settings.theme"), self.theme)
        form.addRow(t("settings.language"), self.language)
        card.box.addLayout(form)
        self.body.addWidget(card)
        self.update_card = UpdateCard(window)
        self.body.addWidget(self.update_card)
        card = Card(t("settings.data"))
        card.text(t("settings.log", path=paths.state_dir() / "linux-toolkit.log"), "muted")
        card.row(button(t("settings.open_log"), lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.state_dir())))),
                 button(t("settings.clear_history"), self.clear_history))
        self.body.addWidget(card)
        self.body.addStretch(1)

    def clear_history(self):
        self.ctx.history.clear()
        self.window_.notify(t("settings.history_cleared"))
