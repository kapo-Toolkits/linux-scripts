# Release checklist for 2.0.0

Not releasable yet. Before a release:

- [ ] CI green on the pull request, including `toolkit-v2` and `toolkit-v2-distros`
- [ ] Try on a real desktop: install and remove one apt package, one Flatpak, one release recipe (pkexec dialog)
- [ ] Try QGIS install / launch / remove from the GIS page
- [ ] Eject a real USB drive (also while a file on it is open) and change one autostart entry, then log in again
- [ ] Hotspot with a real adapter: save, start, join with a phone by the QR code, see it in the list, stop; share another
      network (administrator step)
- [ ] Printer with real hardware: find it, add it, print the test page, share it and print from a phone
- [ ] Try both themes and both languages on a real screen (including keyboard only)
- [ ] Decide the v1 tools: port or keep; only then remove v1 windows
- [ ] Install with `./install.sh linux-toolkit` on a real desktop (X11 and Wayland): menu entry, icon in the dock
- [ ] Update from inside the window
- [ ] Set `__version__`, update `CHANGELOG.md`, tag, publish (only with the owner's explicit approval)
