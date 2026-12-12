# Moving from v1 to 2.0

v1 stays recoverable: tag **`v1.0.0`**.

## Plan and state

| Step | State |
|---|---|
| Foundation, providers, catalog, task engine | done |
| PySide6 interface, themes, Georgian / English | done |
| Installer programs in V2 | done, except the Arch User Repository route |
| GIS catalogue in V2 | only QGIS (owner's decision); the rest stays in the v1 installer window |
| QGIS: detect, install, launch, remove | done; nightlies, plugin dependencies, offline copy, doctor stay in the QGIS Installer |
| PrintHub | started from V2; not rewritten |
| OpenGeos removed | done |
| usb-eject, autostart and desktop shortcuts in V2 (System page) | done; USB eject not yet tried with a real drive |
| Wi-Fi hotspot in V2 (System page) | done; not yet tried with a real adapter |
| Bluetooth in V2 (System page), from the `bluetooth-setup` repository | done; not yet tried with a real adapter or device |
| printer-setup in V2 (System ▸ Printing) | done; tried against a real cupsd in a container, not with a real printer or phone |
| Port DevOps Toolbox | **not done**: stays a separate program for now |
| Remove the v1 windows | **not done**: waits for the ports above |
| `install.sh linux-toolkit` and the installer window install V2 | done; not part of `all`. `get.sh` downloads `main`, so it offers V2 only after the merge |
| Update from inside the V2 window | done (Settings); from the git folder it was installed from, not for copies without one |

The v1 programs keep working exactly as before; removing them now would lose functionality.

## For users

Your data stays where it was. V2 adds `~/.config/linux-toolkit/settings.json` and `~/.local/state/linux-toolkit/`
(log and history). It sees programs installed by the v1 installer, because it uses the same detection.

## Differences

* Printers: V2 refuses a name that already exists (`lpadmin` would change that printer; the v1 window did). It asks for
  the administrator password unless you are in the `lpadmin` group. A driver `.deb` is copied, compared with the
  SHA-256 that was shown and installed with `--no-remove`.
* Hotspot: the profile and the shared-network helper are the same as in v1. The driver and Docker fixes stay in
  `hotspot.sh`. As in v1, the password is an argument of one `nmcli` command, so other processes of this computer can
  see it for the moment that command runs; V2 keeps it out of its confirmation window, task output, history and log.
* Removing a package uses `apt-get remove` (v1 used `purge` for the "other programs" packages; recipes keep their own).
* `apt-get install` runs with `--no-remove`.
* AUR packages are not offered by V2 yet.
* USB eject: V2 does not fall back to `pkexec umount` when udisks refuses; it shows the failure and, on request, who
  is using the drive. The drive the system runs from is never offered (the v1 window now refuses it too).
* Autostart: a new command typed in V2 may not contain an inline script (`sh -c '…'`, `python3 -c …`); the v1 window
  still accepts it. Existing entries are shown and managed the same way.
