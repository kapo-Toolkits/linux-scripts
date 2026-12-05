"""--smoke: open every page in both languages and themes, wait for the background reads, report failures."""
from __future__ import annotations

import time

from PySide6.QtWidgets import QApplication


def settle(window, seconds: float = 90) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        if window.background.idle:
            QApplication.processEvents()
            return True
        time.sleep(0.02)
    return False


def visit_all(window) -> int:
    errors: list = []
    window.show_error = errors.append                  # a dialog would wait for ever
    for language, choice in (("en_US", "light"), ("ka_GE", "dark")):
        window.set_language(language)
        window.set_theme(choice)
        for key in list(window.pages):
            window.open_page(key)
            tabs = getattr(window.current, "tabs", None)
            for index in range(tabs.count() if tabs else 1):
                if tabs:
                    tabs.setCurrentIndex(index)
                if not settle(window):
                    errors.append(f"{key}: still loading")
    for error in errors:
        print("smoke:", error)
    window.background.shutdown()
    window.ctx.tasks.shutdown(10)
    print("smoke:", "FAILED" if errors else "ok")
    return 1 if errors else 0
