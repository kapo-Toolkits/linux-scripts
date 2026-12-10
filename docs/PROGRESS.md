# Progress

Branch `feat/linux-toolkit-v2`. Resume from here and the Git history.

## 2026-12-10: Bluetooth back in the toolkit

**Done:** *System ▸ Bluetooth* (`common/lsbluetooth.py`, `integrations/bluetooth.py`, `pages/bluetooth_tab.py`), from
the repository `kapo-Toolkits/bluetooth-setup`; its fixtures are in `tests/fixtures/`. Not tried with a real adapter
(the owner's computer had none plugged in). Whether that repository is deleted or archived is the owner's decision.

## 2026-12-05: only QGIS left of the GIS catalogue

Owner's decision: the V2 catalog keeps the three QGIS entries; the other GIS entries (from `installer/gis.json`) are gone
from V2. The v1 installer window keeps them.

## 2026-12-05: update from inside the V2 window

**Done:** *Settings ▸ Linux Toolkit itself* (`integrations/selfupdate.py`, `pages/update_card.py`). `install.sh` writes
`install-source` (folder, prefix, commit, branch) into the installed copy. Looking fetches only; updating merges exactly
the shown commit (fast-forward) and runs that folder's `install.sh` as the user; then offers a restart. Checked with real
git repositories (`tests/v2/test_selfupdate.py`) and, installed for real, in `tests/real_v2_install_test.sh` (its local
repository stands for GitHub). Not tried: the button on a real desktop, the restart there.

**Next:** the owner tries it on the real desktop; then decide about DevOps Toolbox and removing the other v1 windows.

## 2026-12-05 (after #71): `main` merged again

#71 (Manjaro bootstrap message) was merged into `main` on the owner's word, and `main` into this branch. Nothing waits on
`main` now.

## 2026-12-05 (last): V2 can be installed

**Done:** `./install.sh linux-toolkit` (copy under `<prefix>/lib/linux-toolkit`, system PySide6 or a private venv, menu
entry, icon), offered in the installer window; `tests/real_v2_install_test.sh` (also in CI). Decided with the owner's
"go on" after the recommendation: DevOps Toolbox stays a separate program for now.

**Next:** update from inside the V2 window; the owner tries it on the real desktop; then decide about DevOps Toolbox and
removing the other v1 windows.

## 2026-12-05 (late night): printer-setup ported

**Done:** System ▸ Printing got *Add a printer* and *Phones* (`integrations/printer_setup.py`, `app/pages/printing_tabs.py`);
the logic moved to `common/lsprinter.py`, shared with the v1 window. New `tests/real_printer_v2_container_test.py`
(real cupsd and dpkg in a container; also in CI).

**Not verified:** no real printer, driver from a maker, or phone.

**Next:** DevOps Toolbox and the updater; then `install.sh` / `get.sh` installing V2 before any v1 window is removed.

## 2026-12-05 (night, later): `main` with Tetheron merged here

**Done:** #72 merged into `main` (on the owner's word) and `main` into this branch; Tetheron added to the V2 catalog and
recipes, its shortcut entry moved to `common/lsshortcuts.py`, its notes shown in the confirmation. The v1 installer
steps installed and purged `tether` 0.5.0 in a throwaway Ubuntu 24.04 container; its window and service were not run.

## 2026-12-05 (night): Wi-Fi hotspot ported

**Done:** System page tab *Hotspot* (`integrations/hotspot.py`, `app/pages/hotspot_tab.py`); the profile and
connected-device reading moved to `common/lshotspot.py`, shared with the v1 window. `Step` got `secrets`, so a password
is not shown or stored.

**Not verified:** nothing touched a real NetworkManager; the tests use made-up `nmcli` answers.

**Next:** `printer-setup`.

## 2026-12-05 (evening): desktop shortcuts ported

**Done:** System page tab *Shortcuts* (`integrations/shortcuts.py`); the list and file handling moved to
`common/lsshortcuts.py`, shared with the v1 window. CI of pull request #70 was green on b293297 before this.

**Waiting on `main`:** #71 (Manjaro bootstrap message) and #72 (Tetheron in the installer). After they are merged:
merge `main` here, move #72's shortcut entry into `common/lsshortcuts.py`, add Tetheron to the V2 catalog and
recipes, and show a program's `notes` in the V2 confirmation.

**Next:** `wifi-hotspot`, then `printer-setup`.

## 2026-12-05 (later): first two v1 tools ported

**Done:** System page tabs *Autostart* and *USB drives* (`integrations/autostart.py`, `integrations/usb.py`); the disk
logic moved to `common/lsdisks.py`, shared with the v1 window; both refuse to eject the drive the system runs from.
PR #70 CI was green on e0aecb6 before this.

**Tests run locally:** see the commit / PR checks. Fake `lsblk` answers and a temporary autostart folder only: no real
drive was ejected and the real autostart folder was not touched.

**Next:** release checklist on a real desktop; port `shortcuts`, then `wifi-hotspot` and `printer-setup`.

## 2026-12-05: phases 1-6 (first working version), part of 7

**Done:** audit and documents; tag `v1.0.0`; `linux_toolkit` package (core, 8 providers, catalog of 92 entries,
application manager, tasks, history, settings, logs); PySide6 interface with 8 pages, Dark / Light / System, Georgian /
English; QGIS, PrintHub / printers and tool integrations; OpenGeos removed; `tests/v2`; CI jobs `toolkit-v2` and
`toolkit-v2-distros`.

**Tests run locally:** `pytest` 125 passed (Python 3.12; 124 + the translation check, which needed `libgssapi-krb5-2`, on a
Python 3.10 image); `ruff`; `mypy` (core, providers, integrations); translation check; `--smoke`; real install / repair /
removal on Debian 13, Ubuntu 24.04, Fedora, Arch, openSUSE Tumbleweed, Alpine containers; v1 `test_units.py` (263),
`test_qgis_installer.py` (239), `test_devops_toolbox.py` (39), `test_installer_window.py` (15, in a container).

**CI:** pull request #70. Later the same day `main` with PR #68 (PrintHub print properties) was merged into this branch.

**Known problems / not done:** see `MIGRATION_V2.md` and `RELEASE.md`. In short: v1 tools not ported and v1 windows not
removed; no AUR route; no end-user installer for V2; privileged flow not tried on a real desktop; repository package search
and AppImage are in the providers but have no page.

**Next (then):** CI green, then the port above.
