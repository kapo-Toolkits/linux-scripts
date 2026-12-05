"""The window: sidebar, pages, and the one path every change takes (plan -> confirmation -> task)."""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QMessageBox, QStackedWidget, QWidget

from ..core.errors import ToolkitError
from ..integrations import printhub, system_tools
from . import theme
from .dialogs import ConfirmDialog, DetailsDialog
from .navigation import PAGES, Sidebar
from .texts import error_text, t
from .widgets import ask, message
from .worker import Background


class MainWindow(QMainWindow):
    def __init__(self, ctx, app, language):
        super().__init__()
        self.ctx, self.app, self.language = ctx, app, language
        self.background = Background(self)
        self.preparing: set = set()
        self.setMinimumSize(780, 520)
        self.resize(1060, 700)
        if ctx.settings["geometry"]:
            self.restoreGeometry(QByteArray.fromBase64(ctx.settings["geometry"].encode()))
        theme.apply(app, ctx.settings["theme"])
        self._build(ctx.settings["page"])
        ctx.bridge.changed.connect(self._on_task)
        for index in range(len(PAGES)):
            QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self, lambda i=index: self.sidebar.list.setCurrentRow(i))
        QShortcut(QKeySequence("Ctrl+F"), self, self.focus_search)
        QShortcut(QKeySequence("Ctrl+T"), self, self.toggle_theme)
        QShortcut(QKeySequence("Ctrl+Q"), self, self.close)
        scheme_changed = getattr(app.styleHints(), "colorSchemeChanged", None)
        if scheme_changed is not None:
            scheme_changed.connect(self._system_scheme)

    def _build(self, page_key: str):
        self.setWindowTitle(t("app.name"))
        central = QWidget()
        line = QHBoxLayout(central)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(0)
        self.sidebar = Sidebar(self)
        self.stack = QStackedWidget()
        self.pages = {}
        for cls in PAGES:
            page = cls(self)
            self.pages[cls.key] = page
            self.stack.addWidget(page)
        line.addWidget(self.sidebar)
        line.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.sidebar.list.currentRowChanged.connect(self._page_changed)
        keys = list(self.pages)
        self.sidebar.list.setCurrentRow(keys.index(page_key) if page_key in keys else 0)
        self.statusBar()

    def _page_changed(self, index: int):
        self.stack.setCurrentIndex(index)
        page = self.stack.currentWidget()
        self.ctx.settings.values["page"] = page.key
        page.shown()

    @property
    def current(self):
        return self.stack.currentWidget()

    def open_page(self, key: str):
        self.sidebar.list.setCurrentRow(list(self.pages).index(key))

    def show_category(self, category: str):
        page = self.pages["software"]
        page.category.setCurrentIndex(page.category.findData(category))
        self.open_page("software")

    def focus_search(self):
        if self.current.key not in ("software", "installed"):
            self.open_page("software")
        self.current.search.setFocus()

    # ----- appearance and language
    def set_theme(self, choice: str):
        self.ctx.settings.set("theme", choice)
        theme.apply(self.app, choice)

    def toggle_theme(self):
        self.set_theme("light" if self.app.property("toolkitTheme") == "dark" else "dark")
        combo = self.pages["settings"].theme
        combo.blockSignals(True)
        combo.setCurrentIndex(combo.findData(self.ctx.settings["theme"]))
        combo.blockSignals(False)

    def _system_scheme(self, *_):
        if self.ctx.settings["theme"] == "system":
            theme.apply(self.app, "system")

    def set_language(self, code: str):
        self.ctx.settings.set("language", code)
        self.language.apply(code)
        key = self.current.key
        old = self.takeCentralWidget()
        old.hide()
        old.deleteLater()
        self._build(key)

    # ----- messages
    def notify(self, text: str):
        self.statusBar().showMessage(text, 8000)

    def show_error(self, error):
        message(self, QMessageBox.Icon.Warning, t("error.title"), error_text(error))

    def inform(self, title: str, text: str):
        message(self, QMessageBox.Icon.Information, title, text)

    def ask(self, title: str, text: str) -> bool:
        return ask(self, title, text)

    def act(self, function, name: str):
        """A quick action (start a program): say that it happens, or why it cannot."""
        try:
            function()
        except ToolkitError as exc:
            self.show_error(exc)
        else:
            self.notify(t("notify.opened", name=name))

    def open_printhub(self):
        if printhub.launch_command() is None:
            message(self, QMessageBox.Icon.Information, "PrintHub", t("print.unavailable"))
        else:
            self.act(printhub.launch, "PrintHub")

    def open_tool(self, tool_id: str):
        self.act(lambda: system_tools.launch(tool_id), t("tool." + tool_id))

    def launch(self, app, status):
        self.act(lambda: self.ctx.manager.launch(app, status), app.text("name", self.ctx.settings.language))

    def verify(self, app):
        name = app.text("name", self.ctx.settings.language)
        self.background.run(lambda: self.ctx.manager.verify(app),
                            lambda s: message(self, QMessageBox.Icon.Information, name,
                                              t("status.verified" if s.installed else "status.not_verified", name=name)),
                            self.show_error)

    def details(self, app, status):
        DetailsDialog(self, app, status).exec()

    # ----- changes
    def request(self, operation: str, app, provider=None, status=None):
        self.run_plan(lambda: self.ctx.manager.plan(operation, app, provider, status),
                      app.text("name", self.ctx.settings.language))

    def run_plan(self, make, name: str):
        """Build the plan in the background (it may look things up), show it, and run it only after a yes."""
        if name in self.preparing:
            return
        self.preparing.add(name)
        self.notify(t("notify.preparing", name=name))

        def ready(plan):
            self.preparing.discard(name)
            self.statusBar().clearMessage()
            if not plan.steps:
                self.show_error(ToolkitError("empty_plan"))
            elif self.confirm(plan, name):
                try:
                    self.ctx.tasks.submit(plan, name)
                except ToolkitError as exc:
                    self.show_error(exc)
                else:
                    self.notify(t("notify.queued", name=name))
                    self.open_page("tasks")

        def failed(error):
            self.preparing.discard(name)
            self.statusBar().clearMessage()
            self.show_error(error)

        self.background.run(make, ready, failed)

    def confirm(self, plan, name: str) -> bool:
        return ConfirmDialog(plan, name, self).exec() == ConfirmDialog.DialogCode.Accepted

    def _on_task(self, task, line):
        self.pages["tasks"].on_task(task, line)
        if line is None and not task.active:
            self.notify(t("notify." + task.state, name=task.title))
            for page in self.pages.values():
                page.system_changed()
            if task.plan.operation == "self_update" and task.state == "succeeded":
                QTimer.singleShot(0, lambda: self.pages["settings"].update_card.updated())

    # ----- leaving
    def closeEvent(self, event):
        tasks = self.ctx.tasks
        if any(x.privileged_running for x in tasks.tasks):
            message(self, QMessageBox.Icon.Warning, t("app.name"), t("close.admin"))
            event.ignore()
            return
        if tasks.busy and not ask(self, t("app.name"), t("close.tasks")):
            event.ignore()
            return
        tasks.shutdown(10)
        self.background.shutdown()
        self.ctx.settings.values["geometry"] = bytes(self.saveGeometry().toBase64()).decode()
        self.ctx.settings.save()
        event.accept()
