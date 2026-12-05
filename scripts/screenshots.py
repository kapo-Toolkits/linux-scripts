#!/usr/bin/env python3
"""Render pages to PNG files: python3 scripts/screenshots.py OUTPUT_DIR [page:theme:language ...] (reads this computer, changes nothing)."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from linux_toolkit.app import context  # noqa: E402
from linux_toolkit.app.i18n import Language  # noqa: E402
from linux_toolkit.app.main_window import MainWindow  # noqa: E402
from linux_toolkit.app.smoke import settle  # noqa: E402
from linux_toolkit.core.history import History  # noqa: E402
from linux_toolkit.core.settings import Settings  # noqa: E402

DEFAULT = ["home:light:en_US", "software:dark:ka_GE", "gis:light:ka_GE", "system:dark:en_US", "settings:light:ka_GE"]


def main(argv):
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    work = Path(tempfile.mkdtemp())
    ctx = context.build(Settings(work / "settings.json"), history=History(work / "history.sqlite3"))
    window = MainWindow(ctx, app, Language(app))
    window.show()
    for shot in argv[1:] or DEFAULT:
        page, theme, language = shot.split(":")
        window.set_language(language)
        window.set_theme(theme)
        window.open_page(page)
        settle(window)
        window.grab().save(str(out / f"{page}-{theme}-{language}.png"))
    ctx.tasks.shutdown(5)


if __name__ == "__main__":
    main(sys.argv[1:])
