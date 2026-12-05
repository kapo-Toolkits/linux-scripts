"""Choosing the language: Qt's translator, fed from resources/translations."""
from __future__ import annotations

from PySide6.QtCore import QLocale, QTranslator

from ..core import paths

TRANSLATIONS = paths.PACKAGE_ROOT / "resources" / "translations"
NAMES = {"en_US": "English", "ka_GE": "ქართული"}          # each language names itself


class Language:
    def __init__(self, app):
        self.app = app
        self.translator = None
        self.code = "en_US"

    def apply(self, code: str) -> str:
        """Switch; English (the source language) when there is no translation file."""
        if self.translator is not None:
            self.app.removeTranslator(self.translator)
            self.translator = None
        self.code = "en_US"
        if code != "en_US":
            translator = QTranslator(self.app)
            if translator.load(str(TRANSLATIONS / f"linux_toolkit_{code}.qm")):
                self.app.installTranslator(translator)
                self.translator, self.code = translator, code
        QLocale.setDefault(QLocale(self.code))
        return self.code
