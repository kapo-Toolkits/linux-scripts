# Installing Linux Toolkit 2.0

## Packages first

Python 3.10 or newer (`python3 --version`), and:

**Debian, Ubuntu, Mint, Pop!_OS** (`.deb`):

```bash
sudo apt update && sudo apt install -y python3 python3-venv curl git libxcb-cursor0
```

**Fedora** (`.rpm`):

```bash
sudo dnf install -y python3 curl git xcb-util-cursor
```

**Arch, Manjaro, EndeavourOS** (update the whole system together with it, partial upgrades break Arch):

```bash
sudo pacman -Syu --needed python curl git xcb-util-cursor
```

**openSUSE Tumbleweed**:

```bash
sudo zypper install python3 curl git libxcb-cursor0
```

## Get it

**One file, no git:** `get.sh` downloads the project and installs and opens Linux Toolkit 2.0 for your user:

```bash
curl -fsSLO https://raw.githubusercontent.com/kapo-Toolkits/linux-scripts/main/get.sh
```

```bash
sh get.sh
```

**From a clone:**

```bash
git clone https://github.com/kapo-Toolkits/linux-scripts.git
cd linux-scripts
```

**Install it** (menu entry *Linux Toolkit*, command `linux-toolkit`; for you only, no password):

```bash
./install.sh --prefix "$HOME/.local" linux-toolkit
```

Without `--prefix` it goes to `/usr/local` for everyone and asks for `sudo`. The program is copied to
`<prefix>/lib/linux-toolkit`, so the checkout may be removed afterwards (updating from the window needs it). When the system has no PySide6 a private
environment is downloaded from PyPI (about 250 MB).

**Or run it from the checkout**, without installing:

```bash
sh scripts/setup-v2.sh                # private .venv with PySide6, ~250 MB, no administrator rights
```

```bash
scripts/linux-toolkit
```

**Update:** in the program, *Settings ▸ Linux Toolkit itself ▸ Look for a new version*. It asks the project's GitHub
repository about the branch of the folder you installed from, shows the new changes, and after your confirmation
fast-forwards that folder and runs its `install.sh` again. Keep the folder for this (and `git` installed). It does not
update a copy made by `get.sh` (run `sh get.sh` again instead), a folder where you changed files or made commits of your own, or one that points to another repository. A copy
under `/usr/local` is not updated from the window: it shows the command to run in a terminal. By hand: pull the newer
version and run the same install command again; the environment is kept.

**Remove:** the same command with `--uninstall`; your settings (`~/.config/linux-toolkit`) and history
(`~/.local/state/linux-toolkit`) stay until you delete them.

If the window does not start with a message about the `xcb` platform plugin, the `libxcb-cursor0` / `xcb-util-cursor`
package above is missing. macOS and Windows are not supported.

## BSD (early, untried)

Software search, install, update and removal, printing through PrintHub and the QGIS installer are written for FreeBSD /
GhostBSD (`pkg`) and OpenBSD (`pkg_add`), but **nothing has been run on a real BSD yet**. Hotspot, Bluetooth and USB are
Linux-only and hidden there. `install.sh` and `get.sh` are made for Linux: run from a clone.

FreeBSD / GhostBSD:

```bash
sudo pkg install -y git python3 py311-pyside6 py311-jsonschema
```

OpenBSD:

```bash
doas pkg_add git python pyside6 py3-jsonschema
```

Then:

```bash
git clone https://github.com/kapo-Toolkits/linux-scripts.git
```

```bash
linux-scripts/scripts/linux-toolkit
```

Changes ask for the password through `pkexec` (install `polkit`), else `sudo` / `doas` without a password prompt.

PySide6 wheels from PyPI need a glibc distribution. On Alpine (musl) the interface is **not** supported.

Do not start it with `sudo`; it refuses. Administrator rights are asked per operation through `pkexec`.

## Printing (CUPS)

PrintHub and *System ▸ Printing* need CUPS running:

| Distribution | Install |
|---|---|
| Debian, Ubuntu, Mint | `sudo apt install cups cups-client cups-filters` |
| Fedora | `sudo dnf install cups cups-client cups-filters` |
| Arch, Manjaro | `sudo pacman -Syu --needed cups cups-filters ghostscript` |
| openSUSE | `sudo zypper install cups cups-client cups-filters` |

Then start it, now and at every boot:

```bash
sudo systemctl enable --now cups.service
```

`lpstat -r` should answer `scheduler is running`. A USB printer may also need its maker's driver: on Debian-based systems a `.deb`
from the maker or a `printer-driver-*` package; on Arch / Manjaro often an AUR package (for example
`epson-inkjet-printer-202101w` for the Epson L1250). Network printers often work without one.

If `pacman` stops with *conflicting files … exists in filesystem*, check each file with `pacman -Qo FILE`; only when no package
owns it, run the same command again with `--overwrite 'FILE'`.
