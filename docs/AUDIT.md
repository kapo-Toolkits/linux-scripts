# Audit of linux-scripts v1 (start of Linux Toolkit 2.0)

Audited commit: `aa37e2c` (tagged `v1.0.0`), 2026-12-05.

## What exists

| Component | Interface | Logic | Tests | Decision for 2.0 |
|---|---|---|---|---|
| `installer/` (program installer, updater, GIS catalogue) | Tk, ~1900 lines | `extras.py` (recipes with key-fingerprint / SHA-256 checks), `programs.json`, `gis.json` | `test_units.py`, `test_installer_window.py`, real container tests | **Reuse the recipes**, replace the window, then retire it |
| `qgis-installer/` | Tk + CLI | clean UI-free package `qgis_installer` (detection, plans, removal, doctor, offline) | `test_qgis_installer.py`, distro and container tests | **Reuse as a library**; its window stays for the advanced features |
| `printhub/` | PySide6 | printing, photo mode, conversion; own i18n and theme | 9 test scripts | **Keep as one program**; V2 starts it and shows printers |
| `devops-toolbox/` | Tk + local web | allowlisted operations, SSH targets | 4 test files | Keep; launched from V2 (not ported) |
| `printer-setup/`, `wifi-hotspot/`, `usb-eject/`, `autostart/`, `shortcuts/` | Tk | mostly inside the GUI file | unit and window tests | Keep; launched from V2 (port later) |
| `common/` | - | tkinter bootstrap, package names per manager | unit tests | Package names moved into the catalog; stays while Tk tools exist |
| `install.sh`, `get.sh`, updater | shell / Python | manifest, no overwriting of foreign files | real install tests | Unchanged in this stage |

## Technical risks found

1. Recipes are shell scripts inside Python. They are reviewed and tested, so V2 runs them through an allowlist instead of
   rewriting them. The catalog cannot add or change a command.
2. Release recipes download as the user, check SHA-256, then install as root from the user's cache. Another process of the
   same user could swap the file in between. Inherited from v1; see `SECURITY.md`.
3. Two catalogues (`programs.json` + `gis.json` for v1, `applications.json` for v2) until the v1 window is retired. A test
   keeps every v1 id present in v2.
4. PySide6 is not packaged by every supported distribution; V2 uses a private virtual environment (~250 MB).
5. CI depends on third-party services (GitHub API rate limits, qgis.org, mirrors) and has failed for that reason.
6. Pull request #68 (PrintHub print properties) was open during the audit; it has since been merged into `main` and this branch.

## OpenGeos

References before removal: `installer/opengeos.json`, the loader and filter in `installer/extras.py`, a window and two
buttons in `installer/installer-gui.py`, its strings, a section of `installer/README.md`, and tests in
`tests/test_units.py` and `tests/test_installer_window.py`. Nothing else depended on them. All removed; the historical
CHANGELOG line stays. The other GIS entries are untouched.
