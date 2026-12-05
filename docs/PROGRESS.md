# Progress

Branch `feat/linux-toolkit-v2`. Resume from here and the Git history.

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

**Next:** get CI green; try the release checklist items on a
real desktop; port `autostart` and `usb-eject` first (smallest).
