import subprocess
import sys

import pytest
from conftest import ROOT, FakeCapture, FakeRecipes
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QPushButton

from linux_toolkit.app import context, theme
from linux_toolkit.app.dialogs import ConfirmDialog, DetailsDialog
from linux_toolkit.app.i18n import Language
from linux_toolkit.app.main_window import MainWindow
from linux_toolkit.app.smoke import settle
from linux_toolkit.app.texts import TEXTS, error_text, t
from linux_toolkit.core import runner
from linux_toolkit.core.errors import ToolkitError
from linux_toolkit.core.history import History
from linux_toolkit.core.settings import Settings
from linux_toolkit.core.task_manager import TaskManager
from linux_toolkit.providers import create_providers


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, make_system, tmp_path, monkeypatch):
    from linux_toolkit.integrations import printhub, qgis
    monkeypatch.setattr(printhub, "printers", lambda: printhub.PrinterReport("", (printhub.Printer("P", "idle", True),)))
    monkeypatch.setattr(qgis.QgisIntegration, "installations", lambda self: [])
    monkeypatch.setattr(qgis.QgisIntegration, "methods", lambda self: [])
    system = make_system("mint")
    providers = create_providers(system, FakeCapture({"dpkg-query": (0, "ii \tgit\t2.43\n")}))
    ran = []
    history = History(tmp_path / "h.sqlite3")
    tasks = TaskManager(history, lambda plan, *a: ran.append(plan) or runner.Result(True))
    ctx = context.build(Settings(tmp_path / "s.json"), system, providers, FakeRecipes(), tasks, history)
    language = Language(app)
    language.apply("en_US")
    w = MainWindow(ctx, app, language)
    w.errors, w.ran = [], ran
    w.show_error = w.errors.append
    w.show()
    assert settle(w)
    yield w
    w.background.shutdown()
    tasks.shutdown(5)
    w.close()
    language.apply("en_US")


def show(w, key):
    w.open_page(key)
    assert settle(w)
    return w.pages[key]


def test_every_page_in_both_languages_and_themes(window):
    for language in ("ka_GE", "en_US"):
        window.set_language(language)
        for mode in ("dark", "light"):
            window.set_theme(mode)
            for key in list(window.pages):
                show(window, key)
    assert window.errors == []


def test_theme_is_applied_and_remembered(window, app):
    window.set_theme("dark")
    assert theme.TOKENS["dark"]["window"] in app.styleSheet() and app.property("toolkitTheme") == "dark"
    window.toggle_theme()
    assert Settings(window.ctx.settings.path)["theme"] == "light"
    window.set_theme("system")
    assert app.property("toolkitTheme") in ("light", "dark")


def test_themes_define_the_same_tokens_and_readable_text():
    assert set(theme.TOKENS["light"]) == set(theme.TOKENS["dark"])

    def luminance(value):
        def channel(c):
            c /= 255
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = (channel(int(value[i:i + 2], 16)) for i in (1, 3, 5))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    for mode, tokens in theme.TOKENS.items():
        for fg, bg in (("text", "window"), ("text", "surface"), ("muted", "surface"), ("accent_text", "accent"),
                       ("ok", "ok_bg"), ("warn", "warn_bg"), ("bad", "bad_bg"), ("text", "selected")):
            high, low = sorted((luminance(tokens[fg]), luminance(tokens[bg])), reverse=True)
            assert (high + 0.05) / (low + 0.05) >= 4.5, (mode, fg, bg)


def test_georgian(window):
    window.set_language("ka_GE")
    assert window.sidebar.list.item(1).text() == "პროგრამების ცენტრი"
    assert t("op.title", operation=t("op.install"), name="git") == "დაყენება: git"
    assert error_text(ToolkitError("not_installed", name="git")) == "git არ არის დაყენებული."
    assert QFontDatabase.families(QFontDatabase.WritingSystem.Georgian), "no font with Georgian letters on this machine"
    assert Settings(window.ctx.settings.path).language == "ka_GE"
    window.set_language("en_US")
    assert window.sidebar.list.item(1).text() == "Software Center"


def test_every_sentence_formats_in_georgian(window):
    import string
    english = {}
    for key, source in TEXTS.items():
        english[key] = sorted(f for _, f, _, _ in string.Formatter().parse(source) if f)
    window.set_language("ka_GE")
    for key, fields in english.items():
        assert sorted(f for _, f, _, _ in string.Formatter().parse(t(key)) if f) == fields, key


def test_software_search_and_installed(window):
    page = show(window, "software")
    page.search.setText("git")
    page.refill()
    assert "git" in page.cards and page.cards["git"].state.text() == "Installed: 2.43"
    installed = show(window, "installed")
    assert set(installed.cards) == {"git"}


def test_nothing_runs_without_a_yes(window):
    git = window.ctx.catalog.get("curl")
    window.confirm = lambda plan, name: False
    window.request("install", git)
    assert settle(window) and window.ctx.tasks.tasks == [] and window.ran == []
    window.confirm = lambda plan, name: True
    window.request("install", git)
    assert settle(window)
    import time
    end = time.monotonic() + 10
    while window.ctx.tasks.busy and time.monotonic() < end:
        QApplication.processEvents()
    QApplication.processEvents()
    assert [p.target for p in window.ran] == ["curl"] and window.current.key == "tasks"
    assert window.ctx.history.latest()[0]["state"] == "succeeded"


def test_confirmation_shows_the_commands_and_defaults_to_cancel(window):
    plan = window.ctx.manager.plan("install", window.ctx.catalog.get("curl"))
    dialog = ConfirmDialog(plan, "curl", window)
    assert "apt-get install -y --no-remove -- curl" in dialog.commands.toPlainText()
    assert dialog.cancel.isDefault() and not dialog.accept_button.isDefault()


def test_details_offer_what_fits_the_state(window):
    catalog = window.ctx.catalog
    for app_id, expected, absent in (("git", "Remove", "Install"), ("curl", "Install", "Remove")):
        app = catalog.get(app_id)
        dialog = DetailsDialog(window, app, window.ctx.manager.status(app))
        texts = [b.text() for b in dialog.findChildren(QPushButton)]
        assert expected in texts and absent not in texts


def test_errors_are_shown_not_swallowed(window):
    window.request("uninstall", window.ctx.catalog.get("curl"))
    assert settle(window) and window.errors and window.errors[0].code == "not_installed"


def test_translations_are_complete():
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "translations.py"), "--check"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_usb_tab_ejects_only_after_a_yes_and_never_the_system_disk(window, monkeypatch):
    from linux_toolkit.core.plan import Plan, Step
    from linux_toolkit.integrations import usb
    disks = [usb.Disk("/dev/sdb", "Stick", "15G", False, (("/dev/sdb1", ("/media/s",)),)),
             usb.Disk("/dev/sda", "", "500G", True, (("/dev/sda1", ("/",)),))]
    monkeypatch.setattr(usb, "disks", lambda: disks)
    monkeypatch.setattr(usb, "eject_plan",
                        lambda path: Plan("eject", path, "udisks", [Step(("udisksctl", "power-off", "-b", path))]))
    page = show(window, "system")
    page.tabs.setCurrentWidget(page.usb)
    assert settle(window)
    buttons = [b for b in page.usb.findChildren(QPushButton) if b.text() == t("usb.eject")]
    assert [b.isEnabled() for b in buttons] == [True, False]
    asked = []
    window.confirm = lambda plan, name: asked.append(plan) or False
    buttons[0].click()
    assert settle(window)
    assert len(asked) == 1 and not window.ran
    window.confirm = lambda plan, name: True
    buttons[0].click()
    assert settle(window)
    window.ctx.tasks.shutdown(5)
    assert [p.operation for p in window.ran] == ["eject"] and not window.errors


def test_autostart_tab_changes_only_after_the_right_questions(window, tmp_path, monkeypatch):
    system = tmp_path / "etc" / "autostart"
    system.mkdir(parents=True)
    (system / "polkit-agent.desktop").write_text("[Desktop Entry]\nName=PolicyKit\nExec=/usr/lib/polkit-agent\n")
    monkeypatch.setenv("XDG_CONFIG_DIRS", str(tmp_path / "etc"))
    mine = tmp_path / "xdg_config_home" / "autostart" / "polkit-agent.desktop"
    page = show(window, "system")
    tab = page.autostart
    page.tabs.setCurrentWidget(tab)
    assert settle(window)
    assert tab.table.rowCount() == 1 and not tab.toggle.isEnabled()
    tab.table.selectRow(0)
    assert tab.toggle.text() == t("autostart.turn_off") and not tab.remove.isEnabled()
    questions = []
    window.ask = lambda title, text: questions.append(text) and False
    tab.toggle.click()                                   # part of the desktop: asks, and "no" changes nothing
    assert len(questions) == 1 and not mine.exists()
    window.ask = lambda title, text: True
    tab.toggle.click()
    assert settle(window)
    assert mine.exists() and tab.selected()["scope"] == "changed"
    assert tab.toggle.text() == t("autostart.turn_on") and tab.remove.text() == t("autostart.reset")
    tab.remove.click()
    assert settle(window)
    assert not mine.exists() and not window.errors


def test_adding_a_program_from_the_dialog(app):
    from linux_toolkit.app.pages.autostart_tab import ApplicationDialog, CommandDialog
    dialog = ApplicationDialog([("Alpha", "/a.desktop"), ("Beta", "/b.desktop")])
    assert dialog.chosen() is None and not dialog.add.isEnabled()
    dialog.list.setCurrentRow(1)
    assert dialog.chosen() == ("Beta", "/b.desktop")
    dialog.search.setText("alp")                         # a hidden line cannot be added
    assert dialog.chosen() is None and not dialog.add.isEnabled()
    command = CommandDialog()
    assert command.delay.maximum() == 600


def test_shortcuts_tab_puts_only_the_ticked_ones(window, tmp_path, monkeypatch):
    from linux_toolkit.integrations import shortcuts
    desk = tmp_path / "Desktop"
    monkeypatch.setattr(shortcuts, "folder", lambda: str(desk))
    page = show(window, "system")
    tab = page.shortcuts
    page.tabs.setCurrentWidget(tab)
    assert settle(window)
    assert tab.table.rowCount() > 5 and not tab.add.isEnabled()
    row = [i.id for i in tab.items].index("devops-toolbox")
    tab.table.item(row, 0).setCheckState(Qt.CheckState.Checked)
    assert tab.add.isEnabled() and tab.checked() == ["devops-toolbox"]
    tab.add.click()
    assert settle(window)
    assert [p.name for p in desk.iterdir()] == ["devops-toolbox.desktop"] and tab.checked() == ["devops-toolbox"]
    tab.remove.click()
    assert settle(window)
    assert list(desk.iterdir()) == [] and not window.errors


def test_hotspot_tab_keeps_the_password_off_the_screen(window, monkeypatch):
    from linux_toolkit.app.pages.hotspot_tab import QrDialog
    from linux_toolkit.core.plan import Plan, Step
    from linux_toolkit.integrations import hotspot
    secret = "correct horse 42"
    status = hotspot.Status((), ({"dev": "wlx9", "ap": True}, {"dev": "wlp0", "ap": False}), "wlx9",
                            ({"dev": "enp1", "connection": "Home"}, {"dev": "wlx9", "connection": "x"}), "enp1",
                            hotspot.Profile("Cafe", 6, secret, True, "wlx9"), True)
    client = {"name": "phone", "ip": "10.42.0.7", "mac": "aa:bb", "signal": -40, "connected": 65, "rx": 2048, "tx": 10}
    monkeypatch.setattr(hotspot, "status", lambda: status)
    monkeypatch.setattr(hotspot, "live", lambda adapter: (True, [client]))
    saved = []
    monkeypatch.setattr(hotspot, "save_plan", lambda *values: saved.append(values) or Plan(
        "hotspot_save", hotspot.NAME, "NetworkManager",
        [Step(("nmcli", "con", "modify", "Hotspot", "wifi-sec.psk", values[2]), secrets=(values[2],))]))
    page = show(window, "system")
    tab = page.hotspot
    page.tabs.setCurrentWidget(tab)
    assert settle(window)
    assert (tab.ssid.text(), tab.channel.currentData(), tab.adapter.currentData(), tab.uplink.currentData()) == ("Cafe", 6, "wlx9", "enp1")
    assert [tab.uplink.itemData(i) for i in range(tab.uplink.count())] == ["", "enp1"]      # never its own adapter
    assert tab.password.echoMode() == tab.password.EchoMode.Password
    assert tab.stop.isEnabled() and not tab.start.isEnabled() and tab.apply_boot.isHidden()
    assert tab.clients.rowCount() == 1
    tab.ssid.setText("typing")
    tab.reload()
    assert settle(window) and tab.ssid.text() == "typing"                                 # refresh keeps what is typed
    shown = []

    def refuse(plan, name):
        dialog = ConfirmDialog(plan, name, window)
        shown.append(dialog.commands.toPlainText())
        return False

    window.confirm = refuse
    tab.save.click()
    assert settle(window)
    assert saved == [("wlx9", "typing", secret, 6, True, "enp1")] and not window.ran
    assert secret not in shown[0] and "wifi-sec.psk" in shown[0]
    codes = []
    tab.qr_dialog = lambda matrix, ssid: codes.append(QrDialog(matrix, ssid, tab))
    tab.code.click()
    assert codes and codes[0].picture.width() > 100
    tab.adapter.setCurrentIndex(1)                                                         # no access point mode
    assert not tab.save.isEnabled() and not window.errors


def test_hotspot_tab_stops_asking_after_one_failure(window, monkeypatch):
    from linux_toolkit.integrations import hotspot
    status = hotspot.Status((), ({"dev": "wlx9", "ap": True},), "wlx9", (), "", None, True)

    def broken(adapter):
        raise ToolkitError("component_missing", name="iw")

    monkeypatch.setattr(hotspot, "status", lambda: status)
    monkeypatch.setattr(hotspot, "live", broken)
    page = show(window, "system")
    page.tabs.setCurrentWidget(page.hotspot)
    assert settle(window)
    assert len(window.errors) == 1 and not page.hotspot.timer.isActive()
    monkeypatch.setattr(hotspot, "live", lambda adapter: (True, []))
    page.hotspot.reload()
    assert settle(window) and page.hotspot.timer.isActive() and len(window.errors) == 1


def test_publisher_notes_are_shown_in_the_chosen_language(window):
    from PySide6.QtWidgets import QLabel

    from linux_toolkit.core.plan import Plan, Step
    plan = Plan("install", "tetheron", "recipe", [Step(("true",))], {"app_notes": {"en": "Listens on port 1", "ka": "უსმენს პორტ 1-ს"}})

    def texts():
        return [w.text() for w in ConfirmDialog(plan, "Tetheron", window).findChildren(QLabel)]

    assert "Listens on port 1" in texts()
    window.set_language("ka_GE")
    assert "უსმენს პორტ 1-ს" in texts()


def test_adding_a_printer_goes_through_the_confirmation(window, monkeypatch):
    from linux_toolkit.core.plan import Plan, Step
    from linux_toolkit.integrations import printer_setup as ps
    usb_printer = ps.Device("usb://EPSON/L1250", "EPSON", "L1250", "usb")
    monkeypatch.setattr(ps, "setup", lambda: ps.Setup((), ("Office",)))
    monkeypatch.setattr(ps, "detect", lambda: [usb_printer])
    monkeypatch.setattr(ps, "drivers", lambda make, model: [("a.ppd", "Epson L1250")])
    monkeypatch.setattr(ps, "queues", lambda: ("Office",))
    asked = []
    monkeypatch.setattr(ps, "add_plan",
                        lambda *values: asked.append(values) or Plan("printer_add", values[1], "CUPS", [Step(("true",))]))
    page = show(window, "system")
    page.tabs.setCurrentWidget(page.printing)
    page.printing.setCurrentWidget(page.add_printer)
    assert settle(window) and settle(window)
    tab = page.add_printer
    assert tab.name.text() == "L1250" and not tab.add.isEnabled() and not tab.driverless.isEnabled()
    tab.search.click()
    assert settle(window) and tab.add.isEnabled()
    window.confirm = lambda plan, name: False
    tab.add.click()
    assert settle(window) and asked == [("usb://EPSON/L1250", "L1250", "a.ppd")] and not window.ran
    reviewed = []
    report = ps.DebReport("/tmp/d.deb", "0" * 64, False, "contents")
    monkeypatch.setattr(ps, "inspect_deb", lambda path, model: report)
    tab.pick_file = lambda: "/tmp/d.deb"
    tab.review = lambda found, model: reviewed.append(found) or False
    tab.deb.click()
    assert settle(window) and reviewed == [report] and not window.ran and not window.errors


def test_a_cups_failure_is_written_on_the_tab(window, monkeypatch):
    from linux_toolkit.integrations import printer_setup as ps

    def broken():
        raise ToolkitError("detect_failed", status=1)

    monkeypatch.setattr(ps, "setup", lambda: ps.Setup(("lpinfo",), ()))
    monkeypatch.setattr(ps, "detect", broken)
    page = show(window, "system")
    page.tabs.setCurrentWidget(page.printing)
    page.printing.setCurrentWidget(page.add_printer)
    assert settle(window) and settle(window)
    tab = page.add_printer
    assert tab.problem.text() and not window.errors and tab.detect.isEnabled() and not tab.search.isEnabled()


def test_phone_sharing_tab(window, monkeypatch):
    from linux_toolkit.app.pages.printing_tabs import DebDialog
    from linux_toolkit.core.plan import Plan, Step
    from linux_toolkit.integrations import printer_setup as ps
    monkeypatch.setattr(ps, "queues", lambda: ("Office",))
    monkeypatch.setattr(ps, "phone_state", lambda name: ps.PhoneState(name, False, True, True, ("ipp://x:631/printers/Office",)))
    monkeypatch.setattr(ps, "share_plan", lambda name, on: Plan(
        "printer_share", name, "CUPS", [Step(("sh", "-c", "true"), privileged=True)], {"explain": "phone.share_explain"}))
    page = show(window, "system")
    page.tabs.setCurrentWidget(page.printing)
    page.printing.setCurrentWidget(page.phones)
    assert settle(window)
    tab = page.phones
    assert tab.addresses.isHidden()
    tab.check.click()
    assert settle(window) and tab.addresses.toPlainText() == "ipp://x:631/printers/Office"
    shown = []

    def refuse(plan, name):
        shown.append([w.text() for w in ConfirmDialog(plan, name, window).findChildren(type(tab.address_title))])
        return False

    window.confirm = refuse
    tab.share.click()
    assert settle(window) and any("Office" in text and "631/tcp" in text for text in shown[0]) and not window.ran
    dialog = DebDialog(ps.DebReport("/a.deb", "0" * 64, True, "body"), "L1250", window)
    assert dialog.cancel.isDefault() and dialog.view.toPlainText() == "body"


def test_updating_the_toolkit_itself(window, monkeypatch, tmp_path):
    from linux_toolkit.core.errors import ToolkitError
    from linux_toolkit.core.plan import Plan, Step
    from linux_toolkit.integrations import selfupdate
    copy = selfupdate.Copy("installed", tmp_path, tmp_path, tmp_path, "a" * 40, "main")
    status = selfupdate.Status(copy, "available", "main", "b" * 40, True, 1, (("bbbbbbb", "<b>news</b>"),), ())
    asked = []
    monkeypatch.setattr(selfupdate, "running_copy", lambda: copy)
    monkeypatch.setattr(selfupdate, "check", lambda c: status)
    monkeypatch.setattr(selfupdate, "plan", lambda s: Plan("self_update", "Linux Toolkit", "git", [Step(("true",))]))
    monkeypatch.setattr(window, "confirm", lambda plan, name: asked.append(plan) or False)
    window.open_page("settings")
    card = window.pages["settings"].update_card
    assert not card.install.isEnabled()
    card.look()
    assert settle(window) and card.status is status
    assert card.install.isEnabled() and "<b>news</b>" in card.changes.text()
    card.update_now()
    assert settle(window) and asked
    assert not window.ctx.tasks.tasks                         # refused in the confirmation: nothing runs

    started, questions = [], []
    monkeypatch.setattr(window, "ask", lambda *a: questions.append(a) or False)
    monkeypatch.setattr("linux_toolkit.core.runner.start_detached", lambda argv: started.append(argv))
    card.updated()
    assert questions and not started and not card.install.isEnabled()
    monkeypatch.setattr(window, "ask", lambda *a: True)
    monkeypatch.setattr(window, "close", lambda: True)
    card.status = status
    card.updated()
    assert started == [[str(tmp_path / "bin" / "linux-toolkit")]]

    def broken(c):
        raise ToolkitError("update_fetch", status=128, path="/x")

    monkeypatch.setattr(selfupdate, "check", broken)
    card.look()
    assert settle(window) and card.check.isEnabled()
    assert "128" in card.result.text() and not card.install.isEnabled()


def test_bluetooth_tab_pairs_and_asks_before_forgetting(window, monkeypatch):
    from linux_toolkit.integrations import bluetooth
    address = "5C:FB:7C:12:34:56"
    adapter = bluetooth.Adapter("hci0", "00:15:83:0C:BF:EB", "4.0", ("BR/EDR", "LE", "SSP"), "0a12:0001", "", True, True, "", False, 0)
    monkeypatch.setattr(bluetooth, "adapters", lambda: [adapter])
    monkeypatch.setattr(bluetooth, "devices", lambda: [bluetooth.Device(address, "JBL <b>", "audio")])
    sent = []

    class FakeBt:
        def __init__(self, on_line, env=None):
            pass

        def send(self, command):
            sent.append(command)

        def close(self):
            sent.append("closed")

    real = bluetooth.Session
    monkeypatch.setattr(bluetooth, "Session", lambda on_line: real(on_line, FakeBt))
    page = show(window, "system")
    page.tabs.setCurrentWidget(page.bluetooth)
    assert settle(window)
    tab = page.bluetooth
    assert tab.table.rowCount() == 1 and tab.scan_button.isEnabled() and not sent       # looking starts nothing
    tab.pair()
    assert not sent                                                  # nothing chosen yet
    tab.table.selectRow(0)
    tab.pair()
    assert f"pair {address}" in sent and f"connect {address}" in sent
    asked = []
    monkeypatch.setattr(window, "ask", lambda title, text: asked.append(text) or False)
    tab.on_line("[agent] Confirm passkey 123456 (yes/no): ")
    assert "123456" in asked[-1] and sent[-1] == "no"
    tab.forget()
    assert f"remove {address}" not in sent
    monkeypatch.setattr(window, "ask", lambda title, text: True)
    tab.forget()
    assert f"remove {address}" in sent and tab.table.rowCount() == 0
    tab.close_session()
    assert sent[-1] == "closed" and tab.session is None
    assert not window.errors


@pytest.mark.parametrize("problem, install", [("no_cups", True), ("cups_down", False), ("", None)])
def test_a_missing_or_silent_cups_has_a_button(window, monkeypatch, problem, install):
    from linux_toolkit.core.plan import Plan, Step
    from linux_toolkit.integrations import printer_setup as ps, printhub
    asked = []
    monkeypatch.setattr(printhub, "printers", lambda: printhub.PrinterReport(problem))
    monkeypatch.setattr(ps, "cups_plan", lambda system, providers, install: asked.append(install) or Plan(
        "cups_install", "CUPS", "apt", [Step(("true",), privileged=True)]))
    window.confirm = lambda plan, name: False
    page = show(window, "system")
    page.tabs.setCurrentWidget(page.printing)
    page.reload()
    assert settle(window)
    buttons = page.findChildren(QPushButton, "cupsButton")
    if install is None:
        assert not buttons
    else:
        buttons[-1].click()
        assert settle(window) and asked == [install] and not window.errors and not window.ran


def test_on_arch_the_driver_button_offers_aur_packages(window, monkeypatch):
    from linux_toolkit.core.plan import Plan, Step
    from linux_toolkit.integrations import aur_driver, printer_setup as ps
    usb_printer = ps.Device("usb://EPSON/L1250", "EPSON", "L1250", "usb")
    monkeypatch.setattr(ps, "setup", lambda: ps.Setup())
    monkeypatch.setattr(ps, "detect", lambda: [usb_printer])
    monkeypatch.setattr(aur_driver, "search", lambda make, model: [("epson-inkjet-printer-202101w", "Epson L1250")])
    asked = []
    monkeypatch.setattr(aur_driver, "plan", lambda name: asked.append(name) or Plan("install", name, "AUR", [Step(("true",))]))
    object.__setattr__(window.ctx.system, "native", "pacman")
    window.confirm = lambda plan, name: False
    page = show(window, "system")
    page.tabs.setCurrentWidget(page.printing)
    page.printing.setCurrentWidget(page.add_printer)
    assert settle(window) and settle(window)
    tab = page.add_printer
    tab.pick_package = lambda found: found[0][0]
    assert tab.packages.isEnabled() and not tab.deb.isEnabled()
    tab.packages.click()
    assert settle(window) and settle(window) and asked == ["epson-inkjet-printer-202101w"] and not window.ran and not window.errors


def test_a_downloaded_package_file_is_shown_as_a_plan_before_anything_runs(window, tmp_path, monkeypatch):
    from linux_toolkit.integrations import foreign_package
    page = show(window, "software")
    package = tmp_path / "tool_1.0_amd64.deb"
    package.write_text("x")
    monkeypatch.setattr(foreign_package, "options", lambda *a: [foreign_package.Option("file", "tool")])
    page.pick_file = lambda: str(package)
    page.pick_option = lambda found: found[0]
    seen = []
    window.confirm = lambda plan, name: seen.append(plan) or False          # the user says no
    page.install_file()
    assert settle(window)
    assert seen[0].steps[0].argv[-1] == str(package) and window.ran == [] and window.errors == []
