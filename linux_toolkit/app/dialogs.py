"""The confirmation shown before anything changes, and the details of one application."""
from __future__ import annotations

from PySide6.QtCore import QLocale, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import QComboBox, QDialog, QFormLayout, QHBoxLayout, QPlainTextEdit, QVBoxLayout

from .texts import t
from .widgets import badge, button, label

# plan detail -> text key; the order they are shown in
_DETAILS = (("folder", "confirm.folder"), ("branch", "confirm.branch"), ("packages", "confirm.packages"), ("fallback", "confirm.fallback"), ("version", "confirm.version"),
            ("file", "confirm.file"), ("mb", "confirm.size"), ("source", "confirm.from"), ("repo", "confirm.url"),
            ("url", "confirm.url"), ("sha256", "confirm.sha256"), ("fingerprint", "confirm.fingerprint"),
            ("repository", "confirm.repository"), ("notes", "confirm.notes"), ("app_notes", "confirm.notes"), ("changes", "confirm.changes"))


def _mono(text: str) -> QPlainTextEdit:
    view = QPlainTextEdit(text)
    view.setReadOnly(True)
    view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
    view.setTabChangesFocus(True)
    return view


def _value(value) -> str:
    if isinstance(value, dict):                  # a text in each language, as programs.json carries it
        return str(value.get(QLocale().name()[:2]) or value.get("en", ""))
    return " ".join(map(str, value)) if isinstance(value, (list, tuple)) else str(value)


class ConfirmDialog(QDialog):
    def __init__(self, plan, name: str, parent=None):
        super().__init__(parent)
        operation = t("op." + plan.operation)
        self.setWindowTitle(t("confirm.title", operation=operation, name=name))
        self.resize(660, 520)
        box = QVBoxLayout(self)
        box.addWidget(label(t("op.title", operation=operation, name=name), "sectionTitle"))
        box.addWidget(label(t("confirm.source", source=plan.source), "muted"))
        box.addWidget(badge(t("confirm.admin" if plan.privileged else "confirm.user"), "warn" if plan.privileged else "ok"))
        box.itemAt(box.count() - 1).widget().setWordWrap(True)
        if plan.details.get("explain"):               # one of the toolkit's own sentences about what is about to happen
            box.addWidget(label(t(plan.details["explain"], name=plan.target)))
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for key, text in _DETAILS:
            if plan.details.get(key):
                value = label(_value(plan.details[key]))
                value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                form.addRow(label(t(text), "muted", wrap=False), value)
        box.addLayout(form)
        if plan.details.get("script"):
            box.addWidget(label(t("confirm.script")))
            box.addWidget(_mono(plan.details["script"]), 2)
        box.addWidget(label(t("confirm.commands")))
        self.commands = _mono(plan.preview())
        box.addWidget(self.commands, 3)
        line = QHBoxLayout()
        line.addStretch(1)
        self.cancel = button(t("common.cancel"), self.reject)
        self.cancel.setDefault(True)                  # Enter must not start a change by accident
        self.accept_button = button(t("common.confirm"), self.accept, primary=True)
        line.addWidget(self.cancel)
        line.addWidget(self.accept_button)
        box.addLayout(line)


class DetailsDialog(QDialog):
    def __init__(self, window, app, status, parent=None):
        super().__init__(parent or window)
        ctx = window.ctx
        language = ctx.settings.language
        name = app.text("name", language)
        self.setWindowTitle(name)
        self.setMinimumWidth(520)
        box = QVBoxLayout(self)
        box.addWidget(label(name, "sectionTitle"))
        box.addWidget(label(app.text("description", language)))
        category = next(c for c in ctx.catalog.categories if c["id"] == app.category)
        form = QFormLayout()
        form.addRow(t("details.category"), label(category["name"][language[:2]]))
        needs = ", ".join(t("details.perm_" + p) for p in app.data["permissions"])
        form.addRow(t("details.permissions"), label(needs))
        self.sources = QComboBox()
        sources = ctx.manager.sources(app)
        for source in sources:
            self.sources.addItem(source.label, source.provider)
        if sources and not status.installed:
            form.addRow(t("details.sources"), self.sources)
        if app.data["user_data"]:
            form.addRow(t("details.data"), label("\n".join(app.data["user_data"])))
        box.addLayout(form)
        if status.installed:
            text = t("status.installed_version", version=status.version) if status.version else t("status.installed")
            box.addWidget(badge(f"{text}  ({status.source.provider})", "ok"))
            if app.data["terminal"]:
                box.addWidget(label(t("details.terminal"), "muted"))
        elif not sources:
            box.addWidget(badge(t("reason." + ctx.manager.unavailable_reason(app)), "off"))
        line = QHBoxLayout()
        if app.data["website"]:
            line.addWidget(button(t("common.website"), lambda: QDesktopServices.openUrl(QUrl(app.data["website"]))))
        line.addStretch(1)

        def act(operation):
            provider = self.sources.currentData() if operation == "install" else None
            self.accept()
            window.request(operation, app, provider, status)

        if status.installed:
            for operation in ("repair", "update", "uninstall"):
                line.addWidget(button(t("common." + operation), lambda o=operation: act(o)))
            line.addWidget(button(t("common.verify"), lambda: (self.accept(), window.verify(app))))
            if ctx.manager.launch_command(app, status):
                line.addWidget(button(t("common.launch"), lambda: (self.accept(), window.launch(app, status)), primary=True))
        elif sources:
            line.addWidget(button(t("common.install"), lambda: act("install"), primary=True))
        line.addWidget(button(t("common.close"), self.reject))
        box.addLayout(line)
