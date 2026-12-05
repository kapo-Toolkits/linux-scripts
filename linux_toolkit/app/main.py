"""Start Linux Toolkit."""
from __future__ import annotations

import argparse
import logging
import os
import sys

from .. import __version__


def parse(argv):
    parser = argparse.ArgumentParser(prog="linux-toolkit", description="Linux Toolkit 2.0")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--smoke", action="store_true", help="open every page once, then quit (used by tests and CI)")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    argv = sys.argv if argv is None else argv
    args = parse(argv[1:])
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from ..core import logs
    from ..core.errors import ToolkitError
    from ..core.paths import PACKAGE_ROOT
    from . import context
    from .i18n import Language
    from .main_window import MainWindow
    from .texts import error_text, t

    # Named before the application exists: Qt tells the desktop portal who it is while starting, and a second name
    # afterwards is refused with a warning. The name is the menu entry's, so the panel shows its icon.
    QGuiApplication.setApplicationName("linux-toolkit")
    QGuiApplication.setDesktopFileName("linux-toolkit")
    app = QApplication.instance() or QApplication(argv[:1])
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(PACKAGE_ROOT / "resources" / "icons" / "linux-toolkit.svg")))
    language = Language(app)
    try:
        from ..core.settings import Settings
        settings = Settings()
        language.apply(settings.language)
        if getattr(os, "geteuid", lambda: 1)() == 0 and not args.smoke:
            QMessageBox.critical(None, t("app.name"), t("root.refused"))
            return 1
        logs.setup()
        ctx = context.build(settings)
    except ToolkitError as exc:
        QMessageBox.critical(None, t("app.name"), error_text(exc))
        return 1
    logging.getLogger("linux_toolkit").info("started %s on %s", __version__, ctx.system.name)
    window = MainWindow(ctx, app, language)
    window.show()
    if args.smoke:
        from .smoke import visit_all
        return visit_all(window)
    return app.exec()
