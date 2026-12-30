# linux-scripts

Practical Linux utilities that solve specific problems — each in its own folder with its own README, each usable on its own.
Most have a small window (English / ქართული) **and** a command line.

პრაქტიკული Linux ხელსაწყოები კონკრეტული ამოცანებისთვის: თითო საქაღალდე, თითო README, თითოეული დამოუკიდებლად მუშაობს.
უმეტესს აქვს პატარა ფანჯარა (EN/ქართული) და ბრძანების ხაზიც.

## Linux Toolkit 2.0

One desktop application to find, install, update, open and remove software, with a QGIS page, printers, hotspot, Bluetooth,
background tasks, Dark / Light themes and English / Georgian. **Linux first**; other systems are not supported.
ერთი აპლიკაცია პროგრამების საძებნად, დასაყენებლად, გასაახლებლად და წასაშლელად; QGIS, პრინტერები, მუქი / ღია თემა,
ქართული / ინგლისური.

![Home, light, English](docs/images/home-light-en_US.png)
![Software Center, dark, Georgian](docs/images/software-dark-ka_GE.png)

**Get it · დაყენება** (no git, no `sudo`):

```bash
curl -fsSLO https://raw.githubusercontent.com/kapo-Toolkits/linux-scripts/main/get.sh
```

```bash
sh get.sh                  # read it first: it is short
```

It downloads the newest commit of `main` over HTTPS into `~/linux-scripts`, installs Linux Toolkit 2.0 into `~/.local` and opens
it (about 250 MB more when the system has no PySide6). Later you start it from the menu or with `linux-toolkit`; to update, run
`sh get.sh` again. Needs Python 3.10+ with `venv`; the packages for your distribution are listed under [Install](#install--დაყენება).

Already have a clone: `./install.sh --prefix ~/.local linux-toolkit` ([details](docs/INSTALLATION.md)).

Tested engine (containers): Debian 13, Ubuntu 24.04, Fedora, Arch, openSUSE Tumbleweed, Alpine (engine only). What is
tested and what is not: [docs/DISTRIBUTIONS.md](docs/DISTRIBUTIONS.md). **Known limitations:** some of the tools below still
open in their own windows, no AUR route yet, the password prompt has had little testing on real desktops and Bluetooth has not
been tried with a real device. [Installation](docs/INSTALLATION.md) · [Architecture](docs/ARCHITECTURE.md) ·
[Development](docs/DEVELOPMENT.md) · [Contributing](docs/CONTRIBUTING.md) · [Security](docs/SECURITY.md) ·
[Migration](docs/MIGRATION_V2.md) · [Progress](docs/PROGRESS.md)

The previous version, without 2.0, stays on the [`legacy-1.x`](https://github.com/kapo-Toolkits/linux-scripts/tree/legacy-1.x)
branch for the time being. · წინა ვერსია დროებით `legacy-1.x` ბრენჩზეა.

## The tools · ხელსაწყოები

| Tool | What it does | რას აკეთებს | Commands | Needs |
|---|---|---|---|---|
| [printhub](printhub/) | Print front-end (Qt): PDF, images, Office files; preview, full print settings, photo mode. *Not in `all`* (Qt download) | ბეჭდვის ფანჯარა: PDF, სურათები, Office; წინასწარი ნახვა, ფოტო-რეჟიმი | `printhub` | PySide6 (system or private venv ~200 MB), CUPS |
| [qgis-installer](qgis-installer/) | Install QGIS the way you choose (official repo latest/LTR/nightly, Flatpak, distro package, AUR…), plus doctor, plugin dependencies, offline copy, full removal | QGIS-ის დაყენება თქვენი არჩევანით, დიაგნოსტიკა, პლაგინების დამოკიდებულებები, სრული წაშლა | `qgis-installer`, `qgis-installer-cli` | python3 |
| [devops-toolbox](devops-toolbox/) | The commands of the MyDevOps notes as click-based, allowlisted operations (146 in 14 themes: network, firewall/UFW, SSH, services, nginx, Docker, Git, users, updates, disk, monitoring, security, database, backups). Preview → confirm → execute; window **and** loopback-only web page; light/dark | MyDevOps-ის ბრძანებები ერთი დაჭერით (146 ოპერაცია 14 თემაში); ფანჯარა და ლოკალური ვებ გვერდი | `devops-toolbox`, `devops-toolbox-web` | `pkexec` (polkit) + the programs an operation uses |

Bluetooth (which adapter works, pairing, sound output) is in Linux Toolkit 2.0: *System ▸ Bluetooth*.

## Supported systems · რაზე მუშაობს

* **Python 3.8 or newer** (CI runs the offline suites on 3.8, 3.9, 3.10, 3.11, 3.12 and 3.13) and `bash` for `install.sh`.
* **Distributions:** CI runs the unit tests, the `install.sh` install/uninstall round trip and a check of every package name the tools suggest on
  **Debian 12, Ubuntu 22.04 and 24.04, Fedora, Arch, openSUSE Tumbleweed and Alpine** (`tests/run-distros.sh`). Package-specific recipes cover apt, dnf,
  zypper, pacman (+ AUR), apk and Flatpak where a tool installs software; the installer window greys out what a system cannot get and says why.
* **Hardware-specific tools** are only as verified as their README says: the hotspot was tried on one Linux Mint machine, printing and
  Bluetooth depend on your devices. The automated tests use fakes and never need real hardware.
* A missing helper (`nmcli`, `udisksctl`, CUPS, `ufw`…) is reported in the tool's own window (EN/KA) with the install command for your package manager.
  `tkinter` is offered automatically on first run.

## Install · დაყენება

The separate tools (PrintHub, DevOps Toolbox, QGIS Installer) can be installed on their own. USB, hotspot, printer setup, autostart and shortcuts are part of 2.0 only; the old separate windows are on `legacy-1.x`.

**From a clone:**

```bash
git clone https://github.com/kapo-Toolkits/linux-scripts.git && cd linux-scripts
./install.sh --prefix ~/.local linux-toolkit   # Linux Toolkit 2.0 itself (the main way)
./install.sh all                         # the separate tools: qgis-installer devops-toolbox (printhub, linux-toolkit by name)
./install.sh --prefix ~/.local all       # no sudo; menu entries land in ~/.local/share/applications
./install.sh --dry-run all               # only print what would be done
```

`install.sh` puts commands in `PREFIX/bin`, menu entries in `PREFIX/share/applications` and shared code in `PREFIX/lib/linux-scripts`. It records
what it installed (path and SHA-256) in `PREFIX/share/linux-scripts/install-manifest` and **never overwrites or removes a file it did not put there**:
a command with the same name from another program stops the install *before* anything is written (`--force` overrides, `--prefix` installs elsewhere).

### Step by step on your distribution · ნაბიჯ-ნაბიჯ თქვენს დისტრიბუციაზე

A Linux desktop is needed (the windows do not open on a server over plain SSH), with Python 3.10 or newer (`python3 --version`).
საჭიროა Linux desktop გარემოთი (SSH-ით შესულ სერვერზე ფანჯრები არ გაიხსნება) და Python 3.10 ან უფრო ახალი.

**1.** Packages · საჭირო პაკეტები:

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

**2.** Download, install and open · ჩამოტვირთეთ, დააყენეთ და გახსენით:

```bash
curl -fsSLO https://raw.githubusercontent.com/kapo-Toolkits/linux-scripts/main/get.sh
```

```bash
sh get.sh
```

**Optional · არასავალდებულო:** QGIS Installer and DevOps Toolbox also need Tk · QGIS Installer-სა და DevOps Toolbox-ს Tk-ც სჭირდება
(`python3-tk` apt / zypper, `python3-tkinter` dnf, `tk` pacman):

```bash
cd ~/linux-scripts && ./install.sh --prefix ~/.local all
```

**Other Linux distributions** · სხვა დისტრიბუციები: install the same things with your package manager. Without apt, dnf, pacman,
zypper or apk the program opens, but it cannot install system packages. Red Hat / Rocky / Alma 9 ship an older Python and are not
tested. Alpine: the engine is tested, the window is not supported. **FreeBSD / GhostBSD and OpenBSD: early and not yet tried
on a real system** ([how to run](docs/INSTALLATION.md#bsd-early-untried)). macOS and Windows are not supported by Linux Toolkit.
· BSD-ის მხარდაჭერა საწყისია და ნამდვილ სისტემაზე ჯერ არ გამოცდილა.

### Debian only · მხოლოდ Debian

**`cdrom:` errors / installing waits for the disc** — a Debian installed from a DVD/USB image keeps the disc as a package source. `./install.sh` notices it and offer to switch it off (a copy of the file is kept; never without your yes, never when there is no network mirror).
DVD/USB-დან დაყენებულ Debian-ში დისკი პაკეტების წყაროდ რჩება. `./install.sh` ამას შენიშნავენ და გამორთვას შემოგთავაზებენ:

```bash
cd ~/linux-scripts && ./install.sh --fix-apt-cdrom
```

**`sudo: command not found` / `not in the sudoers file`** — common on Debian when a root password was set during installation.
ხშირია, თუ Debian-ის დაყენებისას root-ის პაროლი მიუთითეთ. Open a root shell · გახსენით root ტერმინალი:

```bash
su -
```

then (replace `YOUR_USER`), log out and log in again · შემდეგ (`YOUR_USER` ჩაანაცვლეთ), გამოდით სისტემიდან და თავიდან შედით:

```bash
apt install sudo && usermod -aG sudo YOUR_USER
```

CI runs the unit tests and the `install.sh` install/uninstall round trip on Debian 12; hardware-specific features (hotspot, printing) depend on your devices.
CI ამოწმებს unit ტესტებსა და `install.sh`-ით დაყენება-წაშლას Debian 12-ზე; აპარატურაზე დამოკიდებული ფუნქციები (ჰოთსპოტი, ბეჭდვა) თქვენს მოწყობილობებზეა დამოკიდებული.

## Update · განახლება

In Linux Toolkit 2.0: **Settings → Update** shows what is new and applies it. From the terminal, `sh get.sh` does the same. Three situations are handled:

| Your copy is | What happens |
|---|---|
| a git clone | `git fetch`, then `git pull --ff-only` — refused if you changed tracked files |
| a copy without git | the snapshot of the newest commit is downloaded over HTTPS, checked, unpacked in a scratch folder, then applied file by file (atomic renames, old versions backed up to `~/.cache/linux-scripts/update-backup`); **any failure puts everything back**; symbolic links of yours are left as they are |
| a plain copy (USB stick, zip) | "adopted": connected to GitHub with `git`; files of yours that differ are saved to the backup folder first |

Or run `sh get.sh` again.

## Uninstall · წაშლა

```bash
./install.sh --uninstall all             # add --prefix, --desktop, --folders as used when installing
```

Only what the manifest lists (and still looks like the toolkit's own) is removed; foreign files are kept and reported. Linux Toolkit 2.0 removes the programs it installed itself.

## Tests and CI

```bash
python3 tests/test_units.py                      # offline, seconds: programs engine, hotspot logic, install.sh safety, get.sh …
python3 tests/test_qgis_installer.py             # qgis-installer core and CLI
python3 tests/test_devops_toolbox.py             # DevOps Toolbox backend (fake ufw: no real firewall is ever touched)
python3 tests/test_devops_web.py                 # its local web app over real HTTP on a loopback port
xvfb-run -a python3 tests/test_devops_window.py      # the DevOps Tk window under a virtual display
QT_QPA_PLATFORM=offscreen python3 -m pytest tests/v2 # Linux Toolkit 2.0 (needs PySide6, jsonschema, pytest)
tests/run-distros.sh                             # needs docker: unit tests + install round trip + package names on six distributions
tests/run-qgis-containers.sh                     # needs docker: real apt + qgis.org in throwaway containers
```

GitHub Actions runs all of it on every pull request and weekly, plus `ruff`, `shellcheck` on every shell script and a Python 3.8–3.13 matrix.
How to run one piece and what a change needs: [CONTRIBUTING.md](CONTRIBUTING.md).

## More · დამატებით

* [CHANGELOG.md](CHANGELOG.md) — what changed and when · [CONTRIBUTING.md](CONTRIBUTING.md) — how to change something · [SECURITY.md](SECURITY.md) — how to report a problem and what the tools protect against.
* The GUIs share `common/lscommon.py` (tkinter bootstrap, command runner, remembered language in `~/.config/linux-scripts/lang`).
* License: MIT ([LICENSE](LICENSE)).
