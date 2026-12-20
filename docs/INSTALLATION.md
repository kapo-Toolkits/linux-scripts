# Installing Linux Toolkit 2.0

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
environment is downloaded from PyPI (about 250 MB). The installer window (`sh installer/start.sh`) offers the same as
*Linux Toolkit 2.0*.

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

Needs Python 3.10 or newer with `venv`. Debian / Ubuntu / Mint: `sudo apt install git python3-venv`. If the window does
not start with a message about the `xcb` platform plugin, install `libxcb-cursor0`.

PySide6 wheels from PyPI need a glibc distribution. On Alpine (musl) the interface is **not** supported.

Do not start it with `sudo`; it refuses. Administrator rights are asked per operation through `pkexec`.
