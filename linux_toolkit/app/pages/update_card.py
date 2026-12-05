"""Settings: updating Linux Toolkit itself."""
from __future__ import annotations

from ... import __version__
from ...core import runner
from ...core.errors import ToolkitError
from ...integrations import selfupdate
from ..texts import error_text, t
from ..widgets import Card, button


class UpdateCard(Card):
    def __init__(self, window):
        super().__init__(t("update.title"))
        self.window_ = window
        self.status = None
        self.version = self.text(t("update.version", version=__version__))
        self.text(t("update.hint"), "muted")
        self.result = self.text("", "muted")
        self.changes = self.text("")
        self.check = button(t("update.check"), self.look)
        self.install = button(t("update.install"), self.update_now, primary=True)
        self.install.setEnabled(False)
        self.row(self.check, self.install)
        self.result.hide()
        self.changes.hide()

    def _say(self, text: str, changes: str = "") -> None:
        for widget, value in ((self.result, text), (self.changes, changes)):
            widget.setText(value)
            widget.setVisible(bool(value))

    def look(self):
        self.status = None
        self.check.setEnabled(False)
        self.install.setEnabled(False)
        self._say(t("update.checking"))
        self.window_.background.run(lambda: selfupdate.check(selfupdate.running_copy()), self._found, self._failed)

    def _found(self, status):
        self.status = status
        self.check.setEnabled(True)
        self.install.setEnabled(status.state != "current")
        if status.copy.commit:
            self.version.setText(t("update.version", version=f"{__version__} ({status.copy.commit[:7]})"))
        text = t("update." + status.state, branch=status.branch, count=status.count)
        if status.changed:
            text += "\n" + t("update.changed_here", files=", ".join(status.changed[:5]))
        self._say(text, "\n".join(f"{sha}  {title}" for sha, title in status.commits))

    def _failed(self, error):
        self.check.setEnabled(True)
        self._say(error_text(error))

    def update_now(self):
        status = self.status
        if status:
            self.window_.run_plan(lambda: selfupdate.plan(status), "Linux Toolkit")

    def updated(self):
        """The update task succeeded: the running program is still the old one."""
        status, self.status = self.status, None
        self.install.setEnabled(False)
        self._say(t("update.restart_later"))
        if status and self.window_.ask(t("app.name"), t("update.restart")):
            self.restart(status.copy)

    def restart(self, copy):
        if self.window_.close():                       # refused while other changes still run
            try:
                runner.start_detached(selfupdate.restart_command(copy))
            except ToolkitError as exc:
                self.window_.show_error(exc)
