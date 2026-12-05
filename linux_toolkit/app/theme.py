"""Light and dark from one stylesheet: every colour is a token. Widgets set object names or properties, never colours."""
from __future__ import annotations

from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

TOKENS = {
    "light": {"window": "#f4f6f8", "surface": "#ffffff", "sidebar": "#e9edf1", "border": "#d3dae1", "text": "#17212b",
              "muted": "#52606d", "accent": "#1d5fbf", "accent_hover": "#174e9e", "accent_text": "#ffffff",
              "selected": "#d6e4f8", "ok": "#146c3a", "ok_bg": "#dcf2e4", "warn": "#8a4b00", "warn_bg": "#fdecd2",
              "bad": "#a51d2d", "bad_bg": "#fbe0e3", "field": "#ffffff", "disabled": "#8b96a1"},
    "dark": {"window": "#14181d", "surface": "#1d232a", "sidebar": "#181d23", "border": "#313a45", "text": "#e8edf2",
             "muted": "#a7b2be", "accent": "#6aa9ff", "accent_hover": "#8bbdff", "accent_text": "#0b1522",
             "selected": "#26405f", "ok": "#7fdca4", "ok_bg": "#17382a", "warn": "#ffc069", "warn_bg": "#43301a",
             "bad": "#ff9aa5", "bad_bg": "#48222a", "field": "#161b21", "disabled": "#6b7683"},
}

QSS = Template("""
QWidget { color: $text; font-size: 10pt; }
QMainWindow, QDialog, QStackedWidget, QScrollArea, QWidget#page, QWidget#pageBody { background: $window; }
QScrollArea { border: none; }
QLabel { background: transparent; }
QLabel#pageTitle { font-size: 18pt; font-weight: 600; }
QLabel#sectionTitle { font-size: 12pt; font-weight: 600; }
QLabel#cardTitle { font-weight: 600; font-size: 11pt; }
QLabel#muted { color: $muted; }
QLabel[badge="ok"] { color: $ok; background: $ok_bg; border-radius: 8px; padding: 2px 8px; }
QLabel[badge="off"] { color: $muted; border: 1px solid $border; border-radius: 8px; padding: 1px 8px; }
QLabel[badge="warn"] { color: $warn; background: $warn_bg; border-radius: 8px; padding: 2px 8px; }
QLabel[badge="bad"] { color: $bad; background: $bad_bg; border-radius: 8px; padding: 2px 8px; }
QFrame#card { background: $surface; border: 1px solid $border; border-radius: 10px; }
QWidget#sidebar { background: $sidebar; border-right: 1px solid $border; }
QListWidget#nav { background: transparent; border: none; outline: none; }
QListWidget#nav::item { padding: 9px 12px; border-radius: 8px; margin: 1px 6px; }
QListWidget#nav::item:hover { background: $surface; }
QListWidget#nav::item:selected { background: $selected; color: $text; }
QListWidget#nav:focus::item:selected { border: 1px solid $accent; }
QPushButton { background: $surface; border: 1px solid $border; border-radius: 7px; padding: 6px 14px; }
QPushButton:hover { border-color: $accent; }
QPushButton:focus { border: 2px solid $accent; padding: 5px 13px; }
QPushButton:disabled { color: $disabled; border-color: $border; }
QPushButton#primary { background: $accent; color: $accent_text; border-color: $accent; font-weight: 600; }
QPushButton#primary:hover { background: $accent_hover; }
QPushButton#primary:focus { border: 2px solid $text; }
QPushButton#primary:disabled { background: $border; color: $disabled; border-color: $border; }
QLineEdit, QComboBox, QPlainTextEdit, QTableWidget, QDialog QListWidget, QSpinBox { background: $field; border: 1px solid $border; border-radius: 7px; padding: 4px 8px; selection-background-color: $selected; selection-color: $text; }
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QTableWidget:focus, QDialog QListWidget:focus, QSpinBox:focus { border: 2px solid $accent; padding: 3px 7px; }
QComboBox QAbstractItemView { background: $surface; selection-background-color: $selected; selection-color: $text; }
QPlainTextEdit { font-family: monospace; font-size: 9pt; }
QTableWidget { gridline-color: $border; padding: 0; }
QTableWidget:focus { padding: 0; }
QHeaderView::section { background: $sidebar; border: none; border-bottom: 1px solid $border; padding: 6px; font-weight: 600; }
QCheckBox:focus { color: $accent; }
QTabWidget::pane { border: 1px solid $border; border-radius: 8px; }
QTabBar::tab { padding: 7px 16px; border: 1px solid transparent; }
QTabBar::tab:selected { border-bottom: 2px solid $accent; font-weight: 600; }
QProgressBar { border: 1px solid $border; border-radius: 6px; background: $field; text-align: center; max-height: 14px; }
QProgressBar::chunk { background: $accent; border-radius: 5px; }
QStatusBar { background: $sidebar; border-top: 1px solid $border; }
QToolTip { background: $surface; color: $text; border: 1px solid $border; padding: 4px; }
""")


def system_is_dark(app) -> bool:
    scheme = getattr(app.styleHints(), "colorScheme", None)
    if scheme:
        value = scheme()
        if value == Qt.ColorScheme.Dark:
            return True
        if value == Qt.ColorScheme.Light:
            return False
    return app.style().standardPalette().color(QPalette.ColorRole.Window).lightness() < 128


def palette(tokens: dict) -> QPalette:
    result = QPalette()
    roles = {"Window": "window", "WindowText": "text", "Base": "field", "AlternateBase": "surface", "Text": "text",
             "Button": "surface", "ButtonText": "text", "Highlight": "selected", "HighlightedText": "text",
             "ToolTipBase": "surface", "ToolTipText": "text", "PlaceholderText": "muted", "Link": "accent"}
    for role, token in roles.items():
        result.setColor(getattr(QPalette.ColorRole, role), QColor(tokens[token]))
    for role in ("WindowText", "Text", "ButtonText"):
        result.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor(tokens["disabled"]))
    return result


def stylesheet(mode: str) -> str:
    return QSS.substitute(TOKENS[mode])


def apply(app, choice: str) -> str:
    """choice: system, light or dark. Returns the mode used."""
    mode = ("dark" if system_is_dark(app) else "light") if choice == "system" else choice
    app.setStyle("Fusion")
    app.setPalette(palette(TOKENS[mode]))
    app.setStyleSheet(stylesheet(mode))
    app.setProperty("toolkitTheme", mode)
    return mode
