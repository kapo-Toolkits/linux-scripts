# Installing Linux Toolkit 2.0

Status: development version, run from a checkout.

```bash
git clone https://github.com/kapo-Toolkits/linux-scripts.git
cd linux-scripts
git switch feat/linux-toolkit-v2      # until it is merged
sh scripts/setup-v2.sh                # private .venv with PySide6, ~250 MB, no administrator rights
scripts/linux-toolkit
```

Needs Python 3.10 or newer with `venv`. Debian / Ubuntu / Mint: `sudo apt install git python3-venv`. If the window does
not start with a message about the `xcb` platform plugin, install `libxcb-cursor0`.

PySide6 wheels from PyPI need a glibc distribution. On Alpine (musl) the interface is **not** supported.

Do not start it with `sudo`; it refuses. Administrator rights are asked per operation through `pkexec`.

To remove it: delete the checkout, `~/.config/linux-toolkit`, `~/.local/state/linux-toolkit`.
