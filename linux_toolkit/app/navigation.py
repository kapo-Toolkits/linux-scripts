"""The sidebar and the order of the pages."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QListWidget, QListWidgetItem, QStyle, QVBoxLayout, QWidget

from .pages.gis import GisPage
from .pages.home import HomePage
from .pages.settings import SettingsPage
from .pages.software import InstalledPage, SoftwarePage
from .pages.system import SystemPage
from .pages.tasks import TasksPage
from .pages.updates import UpdatesPage
from .texts import t
from .widgets import button, label

PAGES = (HomePage, SoftwarePage, InstalledPage, UpdatesPage, GisPage, SystemPage, TasksPage, SettingsPage)
_ICONS = {"home": "SP_DirHomeIcon", "software": "SP_DriveNetIcon", "installed": "SP_DialogApplyButton",
          "updates": "SP_BrowserReload", "gis": "SP_DirLinkIcon", "system": "SP_ComputerIcon",
          "tasks": "SP_FileDialogDetailedView", "settings": "SP_FileDialogContentsView"}


class Sidebar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(235)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        box = QVBoxLayout(self)
        box.setContentsMargins(4, 14, 4, 10)
        title = label(t("app.name"), "sectionTitle")
        title.setContentsMargins(14, 0, 0, 8)
        box.addWidget(title)
        self.list = QListWidget()
        self.list.setObjectName("nav")
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setWordWrap(True)
        self.list.setIconSize(QSize(16, 16))
        self.list.setAccessibleName(t("app.name"))
        for page in PAGES:
            icon = self.style().standardIcon(getattr(QStyle.StandardPixmap, _ICONS[page.key]))
            self.list.addItem(QListWidgetItem(icon, t("nav." + page.key)))
        box.addWidget(self.list, 1)
        self.theme = button(t("nav.theme"), window.toggle_theme)
        self.theme.setToolTip("Ctrl+T")
        box.addWidget(self.theme)
