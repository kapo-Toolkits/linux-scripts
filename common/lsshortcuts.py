"""Desktop launchers for the toolkit's programs: which ones, where they point, and putting them on or off the
Desktop. No window code: the Tk tool and Linux Toolkit 2.0 both use this."""
import os
import shutil
import subprocess

_here = os.path.dirname(os.path.abspath(__file__))

# id, installed command, program inside the checkout, launcher file name, texts, theme icon
TOOLS = [
    {"id": "linux-toolkit", "cmd": "linux-toolkit", "script": "scripts/run-v2.py", "file": "linux-toolkit.desktop",
     "name": {"en": "Linux Toolkit", "ka": "Linux Toolkit"},
     "comment": {"en": "Software and system center (development version)", "ka": "პროგრამებისა და სისტემის ცენტრი (სამუშაო ვერსია)"},
     "icon": "linux-toolkit", "cats": "System;"},
    {"id": "usb-eject", "cmd": "usb-eject-gui", "script": "usb-eject/usb-eject-gui.py", "file": "usb-eject-gui.desktop",
     "name": {"en": "USB Safe Eject", "ka": "USB უსაფრთხო გამორთვა"},
     "comment": {"en": "Safely unmount and power off a USB drive", "ka": "USB დისკის უსაფრთხო გამორთვა"},
     "icon": "media-eject", "cats": "Utility;System;"},
    {"id": "wifi-hotspot", "cmd": "hotspot-gui", "script": "wifi-hotspot/hotspot-gui.py", "file": "hotspot-gui.desktop",
     "name": {"en": "Wi-Fi Hotspot", "ka": "Wi-Fi Hotspot"},
     "comment": {"en": "Start a Wi-Fi hotspot, QR code, connected devices", "ka": "Wi-Fi Hotspot, QR კოდი, დაკავშირებული მოწყობილობები"},
     "icon": "network-wireless-hotspot", "cats": "Network;Utility;"},
    {"id": "printer-setup", "cmd": "printer-setup", "script": "printer-setup/printer-setup-gui.py", "file": "printer-setup.desktop",
     "name": {"en": "Printer Setup", "ka": "პრინტერის დაყენება"},
     "comment": {"en": "Find a driver and add a printer", "ka": "დრაივერის პოვნა და პრინტერის დამატება"},
     "icon": "printer", "cats": "Settings;HardwareSettings;"},
    {"id": "qgis-installer", "cmd": "qgis-installer", "script": "qgis-installer/qgis-installer-gui.py", "file": "qgis-installer.desktop",
     "name": {"en": "QGIS Installer", "ka": "QGIS-ის დაყენება"},
     "comment": {"en": "Install, update and remove QGIS", "ka": "QGIS-ის დაყენება, განახლება და წაშლა"},
     "icon": "system-software-install", "cats": "System;Utility;"},
    {"id": "devops-toolbox", "cmd": "devops-toolbox", "script": "devops-toolbox/devops-toolbox-gui.py", "file": "devops-toolbox.desktop",
     "name": {"en": "DevOps Toolbox", "ka": "DevOps ხელსაწყოები"},
     "comment": {"en": "UFW firewall rules by click", "ka": "UFW firewall-ის წესები კლიკით"},
     "icon": "preferences-system-network", "cats": "System;Settings;Network;"},
    {"id": "autostart", "cmd": "autostart-manager", "script": "autostart/autostart-gui.py", "file": "autostart-manager.desktop",
     "name": {"en": "Autostart Manager", "ka": "ავტოგაშვების მართვა"},
     "comment": {"en": "Programs that start when you log in: turn on, turn off, add", "ka": "პროგრამები, რომლებიც შესვლისას ეშვება: ჩართვა, გამორთვა, დამატება"},
     "icon": "preferences-system-session", "cats": "Settings;System;"},
    {"id": "balena-etcher", "cmd": "balena-etcher", "script": "", "file": "balena-etcher.desktop",
     "name": {"en": "balenaEtcher", "ka": "balenaEtcher"},
     "comment": {"en": "Write an OS image to a USB stick or SD card", "ka": "OS-ის იმიჯის ჩაწერა USB ფლეშკაზე ან SD ბარათზე"},
     "icon": "balena-etcher", "cats": "Utility;System;"},
    {"id": "ventoy", "cmd": "ventoy", "script": "", "file": "ventoy.desktop",
     "name": {"en": "Ventoy", "ka": "Ventoy"},
     "comment": {"en": "Make a USB stick bootable with many ISO files", "ka": "USB ფლეშკის ჩამტვირთავად გადაქცევა მრავალი ISO ფაილისთვის"},
     "icon": "ventoy", "cats": "System;Utility;"},
    {"id": "android-studio", "cmd": "android-studio", "script": "", "file": "android-studio.desktop",
     "name": {"en": "Android Studio", "ka": "Android Studio"},
     "comment": {"en": "Build apps for Android", "ka": "Android აპლიკაციების შექმნა"},
     "icon": "android-studio", "cats": "Development;IDE;"},
    {"id": "claude-desktop", "cmd": "claude-desktop", "script": "", "file": "claude-desktop.desktop",
     "name": {"en": "Claude Desktop", "ka": "Claude Desktop"},
     "comment": {"en": "Claude app: Chat, Cowork, Code", "ka": "Claude-ის აპლიკაცია: Chat, Cowork, Code"},
     "icon": "claude-desktop", "cats": "Utility;Development;"},
    {"id": "vscode", "cmd": "code", "script": "", "file": "code.desktop",
     "name": {"en": "Visual Studio Code", "ka": "Visual Studio Code"},
     "comment": {"en": "Code editor", "ka": "კოდის რედაქტორი"},
     "icon": "vscode", "cats": "Development;IDE;"},
    {"id": "discord", "cmd": "discord", "script": "", "file": "discord.desktop",
     "name": {"en": "Discord", "ka": "Discord"},
     "comment": {"en": "Chat and voice", "ka": "ჩატი და ხმა"},
     "icon": "discord", "cats": "Network;InstantMessaging;"},
    {"id": "rustdesk", "cmd": "rustdesk", "script": "", "file": "rustdesk.desktop",
     "name": {"en": "RustDesk", "ka": "RustDesk"},
     "comment": {"en": "Remote desktop", "ka": "დისტანციური სამუშაო მაგიდა"},
     "icon": "rustdesk", "cats": "Network;RemoteAccess;"},
    {"id": "tetheron", "cmd": "tether", "script": "", "file": "org.tether.Tether.desktop",
     "name": {"en": "Tetheron", "ka": "Tetheron"},
     "comment": {"en": "Your Android phone on this computer", "ka": "თქვენი Android ტელეფონი ამ კომპიუტერზე"},
     "icon": "org.tether.Tether", "cats": "Network;Utility;"},
    {"id": "bruno", "cmd": "bruno", "script": "", "file": "bruno.desktop",
     "name": {"en": "Bruno", "ka": "Bruno"},
     "comment": {"en": "API client", "ka": "API კლიენტი"},
     "icon": "bruno", "cats": "Development;Network;"},
    {"id": "tern", "cmd": "tern", "script": "", "file": "tern.desktop",
     "name": {"en": "Tern", "ka": "Tern"},
     "comment": {"en": "A terminal with the workspace wired in", "ka": "ტერმინალი, რომელშიც სამუშაო გარემოა ჩაშენებული"},
     "icon": "tern", "cats": "System;TerminalEmulator;"},
    {"id": "tabby", "cmd": "tabby", "script": "", "file": "tabby.desktop",
     "name": {"en": "Tabby", "ka": "Tabby"},
     "comment": {"en": "Terminal with SSH and serial", "ka": "ტერმინალი SSH-ით და serial-ით"},
     "icon": "tabby", "cats": "System;TerminalEmulator;"},
    {"id": "electerm", "cmd": "electerm", "script": "", "file": "electerm.desktop",
     "name": {"en": "Electerm", "ka": "Electerm"},
     "comment": {"en": "SSH, SFTP, telnet and serial client", "ka": "SSH, SFTP, telnet და serial კლიენტი"},
     "icon": "electerm", "cats": "System;TerminalEmulator;Network;"},
    {"id": "winboat", "cmd": "winboat", "script": "", "file": "winboat.desktop",
     "name": {"en": "WinBoat", "ka": "WinBoat"},
     "comment": {"en": "Windows apps on Linux", "ka": "Windows-ის აპები Linux-ზე"},
     "icon": "winboat", "cats": "System;Emulator;"},
    {"id": "artcraft", "cmd": "artcraft-launcher", "script": "", "file": "artcraft-launcher.desktop",
     "name": {"en": "ArtCraft Launcher", "ka": "ArtCraft Launcher"},
     "comment": {"en": "ArtCraft launcher", "ka": "ArtCraft-ის გამშვები"},
     "icon": "ai.storyteller.artcraft-launcher", "cats": "Graphics;"},
    {"id": "codex", "cmd": "codex", "script": "", "file": "codex.desktop", "terminal": True,
     "name": {"en": "Codex (OpenAI)", "ka": "Codex (OpenAI)"},
     "comment": {"en": "OpenAI's coding agent in a terminal", "ka": "OpenAI-ის კოდის აგენტი ტერმინალში"},
     "icon": "utilities-terminal", "cats": "Development;ConsoleOnly;"},
    {"id": "filee", "cmd": "filee", "script": "", "file": "filee.desktop",
     "name": {"en": "Filee", "ka": "Filee"},
     "comment": {"en": "Convert files by dragging them onto a format", "ka": "ფაილების გადაყვანა ფორმატზე გადათრევით"},
     "icon": "system-run", "cats": "Utility;"},
    {"id": "virtualbox", "cmd": "virtualbox", "script": "", "file": "virtualbox.desktop",
     "name": {"en": "VirtualBox", "ka": "VirtualBox"},
     "comment": {"en": "Virtual machines", "ka": "ვირტუალური მანქანები"},
     "icon": "virtualbox", "cats": "System;Emulator;"},
    {"id": "brave", "cmd": "brave-browser", "script": "", "file": "brave-browser.desktop",
     "name": {"en": "Brave Browser", "ka": "Brave Browser"},
     "comment": {"en": "Web browser", "ka": "ბრაუზერი"},
     "icon": "brave-browser", "cats": "Network;WebBrowser;"},
    {"id": "brasero", "cmd": "brasero", "script": "", "file": "brasero.desktop",
     "name": {"en": "Brasero", "ka": "Brasero"},
     "comment": {"en": "Burn CDs and DVDs", "ka": "CD და DVD დისკების ჩაწერა"},
     "icon": "brasero", "cats": "AudioVideo;DiscBurning;"},
    {"id": "xfburn", "cmd": "xfburn", "script": "", "file": "xfburn.desktop",
     "name": {"en": "Xfburn", "ka": "Xfburn"},
     "comment": {"en": "Burn CDs and DVDs (light)", "ka": "CD და DVD დისკების ჩაწერა (მსუბუქი)"},
     "icon": "xfburn", "cats": "AudioVideo;DiscBurning;"},
    {"id": "k3b", "cmd": "k3b", "script": "", "file": "k3b.desktop",
     "name": {"en": "K3b", "ka": "K3b"},
     "comment": {"en": "Burn CDs, DVDs and Blu-ray discs", "ka": "CD, DVD და Blu-ray დისკების ჩაწერა"},
     "icon": "k3b", "cats": "AudioVideo;DiscBurning;"},
    {"id": "printhub", "cmd": "printhub", "script": "printhub/printhub-launcher.sh", "file": "printhub.desktop",
     "name": {"en": "PrintHub", "ka": "PrintHub"},
     "comment": {"en": "Print PDFs, images and Office files", "ka": "PDF-ის, სურათებისა და Office ფაილების ბეჭდვა"},
     "icon": "io.printhub.PrintHub", "cats": "Utility;Printing;Office;"},
]

# ---------------------------------------------------------------- logic (no UI, unit-tested)
def find_root(env=None, here=_here, home=None):
    """The linux-scripts checkout: $TOOLKIT_ROOT, the folder around this file, or the path install.sh remembered."""
    env = os.environ if env is None else env
    home = home or os.path.expanduser("~")
    cands = [env.get("TOOLKIT_ROOT", ""), os.path.dirname(here)]
    try:
        with open(os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "linux-scripts", "root")) as f:
            cands.append(f.read().strip())
    except OSError:
        pass
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "install.sh")):
            return os.path.abspath(c)
    return None


def resolve_exec(tool, root, which=shutil.which, exists=os.path.exists, home=None, bin_dirs=None):
    """-> ('installed', '/abs/cmd') | ('folder', 'python3 /abs/script') | (None, None).
    The user's own install (~/.local/bin) wins over a system-wide one (/usr/local/bin)."""
    home = home or os.path.expanduser("~")
    bin_dirs = bin_dirs or (os.path.join(home, ".local", "bin"), "/usr/local/bin", "/usr/bin")
    found = None
    for d in bin_dirs:
        c = os.path.join(d, tool["cmd"])
        if exists(c) and os.access(c, os.X_OK):
            found = c
            break
    found = found or which(tool["cmd"])
    if found:
        return "installed", os.path.abspath(found)
    if root and tool["script"]:
        script = os.path.join(root, tool["script"])
        if exists(script):
            return "folder", ("sh " if script.endswith(".sh") else "python3 ") + script
    return None, None


def desktop_dir(run=subprocess.run, home=None):
    home = home or os.path.expanduser("~")
    try:
        out = run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5).stdout.strip()
        if out and out != home:
            return out
    except Exception:  # noqa: BLE001
        pass
    return os.path.join(home, "Desktop")


def entry_text(tool, exec_line, workdir=None):
    lines = ["[Desktop Entry]", "Type=Application", f"Name={tool['name']['en']}", f"Name[ka]={tool['name']['ka']}",
             f"Comment={tool['comment']['en']}", f"Comment[ka]={tool['comment']['ka']}", f"Exec={exec_line}",
             f"Icon={tool['icon']}", "Terminal=" + ("true" if tool.get("terminal") else "false"), f"Categories={tool['cats']}", f"X-Toolkit-Id={tool['id']}"]
    if workdir:
        lines.append(f"Path={workdir}")
    return "\n".join(lines) + "\n"


def is_ours(path, tool):
    """Only launchers of this toolkit are replaced/removed: our marker, or the command / program of this tool in Exec."""
    try:
        with open(path, errors="replace") as f:
            text = f.read()
    except OSError:
        return False
    if f"X-Toolkit-Id={tool['id']}" in text:
        return True
    execs = [ln[5:].strip() for ln in text.splitlines() if ln.startswith("Exec=")]
    names = (tool["cmd"], os.path.basename(tool["script"]))
    return any(os.path.basename(e.split()[-1] if e.split() else "") in names or
               any(n in e for n in names) for e in execs)


def add_shortcut(tool, root, deskdir, **kw):
    """-> ('added', path) | ('missing', None) | ('foreign', path)"""
    kind, exec_line = resolve_exec(tool, root, **kw)
    if not kind:
        return "missing", None
    path = os.path.join(deskdir, tool["file"])
    if os.path.exists(path) and not is_ours(path, tool):
        return "foreign", path
    os.makedirs(deskdir, exist_ok=True)
    workdir = os.path.dirname(os.path.join(root, tool["script"])) if kind == "folder" else None
    with open(path, "w") as f:
        f.write(entry_text(tool, exec_line, workdir))
    os.chmod(path, 0o755)
    if shutil.which("gio"):
        subprocess.run(["gio", "set", path, "metadata::trusted", "true"], capture_output=True)
    return "added", path


def remove_shortcut(tool, deskdir):
    """-> 'removed' | 'absent' | 'foreign'"""
    path = os.path.join(deskdir, tool["file"])
    if not os.path.exists(path):
        return "absent"
    if not is_ours(path, tool):
        return "foreign"
    os.remove(path)
    return "removed"
