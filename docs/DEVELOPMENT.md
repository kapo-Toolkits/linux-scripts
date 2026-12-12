# Development

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest              # headless; fake package managers
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python scripts/translations.py --check
QT_QPA_PLATFORM=offscreen .venv/bin/python -m linux_toolkit --smoke
.venv/bin/python scripts/screenshots.py /tmp/shots
```

Rules:

* No test may install, remove or ask for a password on the machine running it. Real changes only in
  `tests/v2/distro_probe.sh`, which refuses to run outside a container.
* Never `shell=True`; never put catalog or user text into a shell script.
* User-facing sentences go into `app/texts.py` (see `LOCALIZATION.md`); colours into `app/theme.py` tokens.
* New program: add it to `catalog/applications.json` (while v1 exists, also to its lists). New recipe: implement and test it
  in `installer/extras.py`, then add it to `integrations/recipes.py`.

The v1 tests (`tests/test_*.py`) still run as before.
