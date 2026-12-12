# Architecture of Linux Toolkit 2.0

```
linux_toolkit/
  app/            PySide6 interface: window, navigation, pages/, dialogs, theme, texts, i18n, worker
  core/           no Qt: platform detection, plans, runner, catalog, application manager, tasks, history, settings, logs
  providers/      apt, dnf, pacman, zypper, apk, flatpak, snap, appimage behind one interface
  integrations/   v1 recipes (allowlist), QGIS, PrintHub / printers, printer setup, USB eject, hotspot, autostart, shortcuts, the tools not ported yet
  catalog/        applications.json, categories.json, schema.json (JSON Schema)
  resources/      translations (.ts / .qm)
```

Dependencies point one way: `app → integrations / core → providers`. `core`, `providers` and `integrations` never import Qt.

## One path for every change

1. A page asks the `ApplicationManager` (or QGIS integration, or a provider) for a **Plan**: steps as argument lists, each
   marked administrator or user, plus details (version, file, SHA-256, fingerprint, repository, script). A step may name
   `secrets` (a Wi-Fi password): they are hidden wherever the command or its output is shown or stored.
2. `ConfirmDialog` shows the source, the details and the exact commands. Cancel is the default button.
3. `TaskManager` runs plans one at a time in a thread; `core.runner` is the only code that starts processes.
4. Output, state and history (SQLite) are shown on the Tasks page.

Read-only questions (installed packages, updates, printers) run in Qt's thread pool with a time limit and the C locale.

## Providers

`is_available, search, install, uninstall, update, repair, refresh, list_installed, list_updates, verify, get_version`.
`install` / `uninstall` / `update` / `repair` / `refresh` only **build** plans. What a package system cannot do raises
`UnsupportedOperation` (for example Arch single-package upgrades, AppImage search). The native manager is chosen by the
distribution family and is never replaced by another one; image-based systems do not use it at all.

## Catalog

Data only: ids, bilingual names and descriptions, supported families, installation sources (`package` names per manager,
`flatpak` ref, `snap` name, `recipe` id), launch command as an argument list, verification and uninstall method, website,
dependencies, architecture, permissions, user data folders. Package names live inside the `package` source (they differ
per manager). The schema refuses unknown fields; an unknown recipe name is refused at load.

## Decisions

* **Package name `linux_toolkit`** instead of top-level `app/`, `core/`: no generic module names on the path.
* **Python 3.10+** rather than 3.11+: Ubuntu 22.04 and Linux Mint 21 ship 3.10.
* **Recipes and the QGIS core are imported from their v1 folders**, so there is one implementation while both front ends
  exist. Moving them into the package is part of retiring v1. Until then V2 runs from a checkout.
* **Core uses threads, not QThread**, so it can be tested and reused without Qt; the interface bridges with signals.
* **Progress is by step.** Package managers do not report reliable percentages; none are invented.

## Other platforms

`core.platform` reports the operating system; Linux managers are only detected on Linux. A future Windows (WinGet) or
macOS (Homebrew) provider is a subclass of `Provider` added to `providers.PROVIDER_CLASSES`, a manager id in
`core.platform.MANAGER_COMMANDS`, and a catalog source type. Nothing else is claimed: only Linux is supported.
