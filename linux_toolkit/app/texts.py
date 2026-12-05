"""Every sentence the interface shows, in one place. English is the source language; translations live in
resources/translations/*.ts (Qt Linguist). Pages ask for a key: ``t("software.search")``."""
from __future__ import annotations

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication

CONTEXT = "Toolkit"

TEXTS = {
    "app.name": QT_TRANSLATE_NOOP("Toolkit", "Linux Toolkit"),
    "nav.home": QT_TRANSLATE_NOOP("Toolkit", "Home"),
    "nav.software": QT_TRANSLATE_NOOP("Toolkit", "Software Center"),
    "nav.installed": QT_TRANSLATE_NOOP("Toolkit", "Installed Applications"),
    "nav.updates": QT_TRANSLATE_NOOP("Toolkit", "Updates"),
    "nav.gis": QT_TRANSLATE_NOOP("Toolkit", "QGIS / GIS"),
    "nav.system": QT_TRANSLATE_NOOP("Toolkit", "System"),
    "nav.tasks": QT_TRANSLATE_NOOP("Toolkit", "Tasks"),
    "nav.settings": QT_TRANSLATE_NOOP("Toolkit", "Settings"),
    "nav.theme": QT_TRANSLATE_NOOP("Toolkit", "Switch light / dark"),

    "common.ok": QT_TRANSLATE_NOOP("Toolkit", "OK"),
    "common.yes": QT_TRANSLATE_NOOP("Toolkit", "Yes"),
    "common.no": QT_TRANSLATE_NOOP("Toolkit", "No"),
    "common.install": QT_TRANSLATE_NOOP("Toolkit", "Install"),
    "common.uninstall": QT_TRANSLATE_NOOP("Toolkit", "Remove"),
    "common.update": QT_TRANSLATE_NOOP("Toolkit", "Update"),
    "common.repair": QT_TRANSLATE_NOOP("Toolkit", "Repair"),
    "common.launch": QT_TRANSLATE_NOOP("Toolkit", "Open"),
    "common.details": QT_TRANSLATE_NOOP("Toolkit", "Details"),
    "common.refresh": QT_TRANSLATE_NOOP("Toolkit", "Refresh"),
    "common.cancel": QT_TRANSLATE_NOOP("Toolkit", "Cancel"),
    "common.close": QT_TRANSLATE_NOOP("Toolkit", "Close"),
    "common.confirm": QT_TRANSLATE_NOOP("Toolkit", "Run these commands"),
    "common.website": QT_TRANSLATE_NOOP("Toolkit", "Website"),
    "common.loading": QT_TRANSLATE_NOOP("Toolkit", "Loading…"),
    "common.none": QT_TRANSLATE_NOOP("Toolkit", "Nothing to show."),

    "status.installed": QT_TRANSLATE_NOOP("Toolkit", "Installed"),
    "status.installed_version": QT_TRANSLATE_NOOP("Toolkit", "Installed: {version}"),
    "status.not_installed": QT_TRANSLATE_NOOP("Toolkit", "Not installed"),
    "status.checking": QT_TRANSLATE_NOOP("Toolkit", "Checking…"),
    "status.verified": QT_TRANSLATE_NOOP("Toolkit", "{name} is installed and was found on this computer."),
    "status.not_verified": QT_TRANSLATE_NOOP("Toolkit", "{name} was not found on this computer."),
    "common.verify": QT_TRANSLATE_NOOP("Toolkit", "Verify"),

    "home.welcome": QT_TRANSLATE_NOOP("Toolkit", "Your Linux computer, in one place"),
    "home.system": QT_TRANSLATE_NOOP("Toolkit", "This computer"),
    "home.catalog": QT_TRANSLATE_NOOP("Toolkit", "Software"),
    "home.catalog_text": QT_TRANSLATE_NOOP("Toolkit", "{total} programs in the catalog, {here} can be installed here."),
    "home.installed_text": QT_TRANSLATE_NOOP("Toolkit", "{count} catalog programs are installed."),
    "home.sources": QT_TRANSLATE_NOOP("Toolkit", "Package sources on this computer: {list}"),
    "home.browse": QT_TRANSLATE_NOOP("Toolkit", "Browse software"),
    "home.printing": QT_TRANSLATE_NOOP("Toolkit", "Printing"),
    "home.gis": QT_TRANSLATE_NOOP("Toolkit", "Maps and GIS"),
    "home.open_gis": QT_TRANSLATE_NOOP("Toolkit", "Open the GIS center"),

    "software.search": QT_TRANSLATE_NOOP("Toolkit", "Search programs…"),
    "software.all": QT_TRANSLATE_NOOP("Toolkit", "All categories"),
    "software.available_only": QT_TRANSLATE_NOOP("Toolkit", "Only what can be installed here"),
    "software.count": QT_TRANSLATE_NOOP("Toolkit", "{count} programs"),
    "software.via": QT_TRANSLATE_NOOP("Toolkit", "from {source}"),

    "reason.website_only": QT_TRANSLATE_NOOP("Toolkit", "No package here: see the project's website."),
    "reason.wrong_architecture": QT_TRANSLATE_NOOP("Toolkit", "Not published for this processor."),
    "reason.needs_flatpak": QT_TRANSLATE_NOOP("Toolkit", "Needs Flatpak, which is not installed."),
    "reason.wrong_distribution": QT_TRANSLATE_NOOP("Toolkit", "Not offered for this distribution."),

    "installed.hint": QT_TRANSLATE_NOOP("Toolkit", "Programs from the catalog that were found on this computer."),

    "updates.check": QT_TRANSLATE_NOOP("Toolkit", "Check for updates"),
    "updates.refresh_lists": QT_TRANSLATE_NOOP("Toolkit", "Download new package lists"),
    "updates.all": QT_TRANSLATE_NOOP("Toolkit", "Update everything from {source}"),
    "updates.selected": QT_TRANSLATE_NOOP("Toolkit", "Update selected"),
    "updates.not_checked": QT_TRANSLATE_NOOP("Toolkit", "Not checked yet. Checking only reads; nothing is changed."),
    "updates.found": QT_TRANSLATE_NOOP("Toolkit", "{count} updates available."),
    "updates.none": QT_TRANSLATE_NOOP("Toolkit", "No updates found in the current package lists."),
    "updates.source_failed": QT_TRANSLATE_NOOP("Toolkit", "{source} could not be asked: {reason}"),
    "updates.col_name": QT_TRANSLATE_NOOP("Toolkit", "Package"),
    "updates.col_source": QT_TRANSLATE_NOOP("Toolkit", "Source"),
    "updates.col_old": QT_TRANSLATE_NOOP("Toolkit", "Installed version"),
    "updates.col_new": QT_TRANSLATE_NOOP("Toolkit", "New version"),

    "gis.installations": QT_TRANSLATE_NOOP("Toolkit", "QGIS on this computer"),
    "gis.none": QT_TRANSLATE_NOOP("Toolkit", "QGIS was not found."),
    "gis.methods": QT_TRANSLATE_NOOP("Toolkit", "Install QGIS"),
    "gis.no_method": QT_TRANSLATE_NOOP("Toolkit", "No supported way to install QGIS on this system was found."),
    "gis.official_latest": QT_TRANSLATE_NOOP("Toolkit", "Official qgis.org repository: latest release"),
    "gis.official_ltr": QT_TRANSLATE_NOOP("Toolkit", "Official qgis.org repository: long-term release"),
    "gis.advanced": QT_TRANSLATE_NOOP("Toolkit", "Open the full QGIS Installer"),
    "gis.advanced_text": QT_TRANSLATE_NOOP("Toolkit", "Nightly builds, plugin dependencies, offline copies, diagnostics and complete removal are in the QGIS Installer."),
    "gis.software": QT_TRANSLATE_NOOP("Toolkit", "GIS software"),
    "gis.software_button": QT_TRANSLATE_NOOP("Toolkit", "Show GIS programs"),
    "gis.row": QT_TRANSLATE_NOOP("Toolkit", "QGIS {version} ({kind})"),

    "system.info": QT_TRANSLATE_NOOP("Toolkit", "Information"),
    "system.printing": QT_TRANSLATE_NOOP("Toolkit", "Printing"),
    "system.tools": QT_TRANSLATE_NOOP("Toolkit", "Tools"),
    "system.distribution": QT_TRANSLATE_NOOP("Toolkit", "Distribution"),
    "system.family": QT_TRANSLATE_NOOP("Toolkit", "Family"),
    "system.arch": QT_TRANSLATE_NOOP("Toolkit", "Processor"),
    "system.desktop": QT_TRANSLATE_NOOP("Toolkit", "Desktop"),
    "system.session": QT_TRANSLATE_NOOP("Toolkit", "Session"),
    "system.native": QT_TRANSLATE_NOOP("Toolkit", "Native package manager"),
    "system.managers": QT_TRANSLATE_NOOP("Toolkit", "Found package managers"),
    "system.immutable": QT_TRANSLATE_NOOP("Toolkit", "Image-based system: the classic package manager is not used."),
    "system.unknown": QT_TRANSLATE_NOOP("Toolkit", "unknown"),

    "print.open": QT_TRANSLATE_NOOP("Toolkit", "Open PrintHub"),
    "print.setup": QT_TRANSLATE_NOOP("Toolkit", "Add or repair a printer"),
    "print.text": QT_TRANSLATE_NOOP("Toolkit", "PrintHub prints PDF, pictures and office files with a preview and a photo mode."),
    "print.no_cups": QT_TRANSLATE_NOOP("Toolkit", "CUPS, the printing system, is not installed."),
    "print.cups_down": QT_TRANSLATE_NOOP("Toolkit", "CUPS is installed but is not answering."),
    "print.no_printers": QT_TRANSLATE_NOOP("Toolkit", "No printers are set up."),
    "print.idle": QT_TRANSLATE_NOOP("Toolkit", "ready"),
    "print.printing": QT_TRANSLATE_NOOP("Toolkit", "printing"),
    "print.disabled": QT_TRANSLATE_NOOP("Toolkit", "stopped (disabled)"),
    "print.unknown": QT_TRANSLATE_NOOP("Toolkit", "state unknown"),
    "print.default": QT_TRANSLATE_NOOP("Toolkit", "default printer"),
    "print.unavailable": QT_TRANSLATE_NOOP("Toolkit", "PrintHub is not installed. Run: ./install.sh printhub"),

    "tool.usb-eject": QT_TRANSLATE_NOOP("Toolkit", "USB eject: safely power off USB drives"),
    "tool.wifi-hotspot": QT_TRANSLATE_NOOP("Toolkit", "Wi-Fi hotspot"),
    "tool.printer-setup": QT_TRANSLATE_NOOP("Toolkit", "Printer setup and phone printing"),
    "tool.autostart": QT_TRANSLATE_NOOP("Toolkit", "Programs that start at login"),
    "tool.devops-toolbox": QT_TRANSLATE_NOOP("Toolkit", "DevOps Toolbox"),
    "tool.qgis-installer": QT_TRANSLATE_NOOP("Toolkit", "QGIS Installer"),
    "tool.shortcuts": QT_TRANSLATE_NOOP("Toolkit", "Desktop shortcuts"),
    "tool.note": QT_TRANSLATE_NOOP("Toolkit", "These tools still open in their own windows."),

    "tasks.running": QT_TRANSLATE_NOOP("Toolkit", "Current tasks"),
    "tasks.history": QT_TRANSLATE_NOOP("Toolkit", "History"),
    "tasks.output": QT_TRANSLATE_NOOP("Toolkit", "Output"),
    "tasks.col_task": QT_TRANSLATE_NOOP("Toolkit", "Task"),
    "tasks.col_state": QT_TRANSLATE_NOOP("Toolkit", "State"),
    "tasks.col_step": QT_TRANSLATE_NOOP("Toolkit", "Progress"),
    "tasks.col_when": QT_TRANSLATE_NOOP("Toolkit", "Finished"),
    "tasks.step": QT_TRANSLATE_NOOP("Toolkit", "step {step} of {total}"),
    "tasks.cancel_admin": QT_TRANSLATE_NOOP("Toolkit", "The administrator step that is running will finish; nothing after it will start."),

    "state.queued": QT_TRANSLATE_NOOP("Toolkit", "waiting"),
    "state.running": QT_TRANSLATE_NOOP("Toolkit", "running"),
    "state.succeeded": QT_TRANSLATE_NOOP("Toolkit", "done"),
    "state.failed": QT_TRANSLATE_NOOP("Toolkit", "failed"),
    "state.cancelled": QT_TRANSLATE_NOOP("Toolkit", "cancelled"),

    "op.install": QT_TRANSLATE_NOOP("Toolkit", "Install"),
    "op.uninstall": QT_TRANSLATE_NOOP("Toolkit", "Remove"),
    "op.update": QT_TRANSLATE_NOOP("Toolkit", "Update"),
    "op.repair": QT_TRANSLATE_NOOP("Toolkit", "Repair"),
    "op.refresh": QT_TRANSLATE_NOOP("Toolkit", "Download package lists"),
    "op.title": QT_TRANSLATE_NOOP("Toolkit", "{operation}: {name}"),

    "settings.appearance": QT_TRANSLATE_NOOP("Toolkit", "Appearance"),
    "settings.theme": QT_TRANSLATE_NOOP("Toolkit", "Theme"),
    "settings.theme_system": QT_TRANSLATE_NOOP("Toolkit", "Same as the system"),
    "settings.theme_light": QT_TRANSLATE_NOOP("Toolkit", "Light"),
    "settings.theme_dark": QT_TRANSLATE_NOOP("Toolkit", "Dark"),
    "settings.language": QT_TRANSLATE_NOOP("Toolkit", "Language"),
    "settings.data": QT_TRANSLATE_NOOP("Toolkit", "Files"),
    "settings.log": QT_TRANSLATE_NOOP("Toolkit", "Log file: {path}"),
    "settings.open_log": QT_TRANSLATE_NOOP("Toolkit", "Open the log folder"),
    "settings.clear_history": QT_TRANSLATE_NOOP("Toolkit", "Clear the history"),
    "settings.history_cleared": QT_TRANSLATE_NOOP("Toolkit", "The history was cleared."),

    "confirm.title": QT_TRANSLATE_NOOP("Toolkit", "Confirm: {operation} {name}"),
    "confirm.source": QT_TRANSLATE_NOOP("Toolkit", "Source: {source}"),
    "confirm.admin": QT_TRANSLATE_NOOP("Toolkit", "Some steps need administrator rights. Your system will ask for the password; the toolkit never sees it."),
    "confirm.user": QT_TRANSLATE_NOOP("Toolkit", "Everything runs as you; no administrator rights are used."),
    "confirm.commands": QT_TRANSLATE_NOOP("Toolkit", "Exactly this will run:"),
    "confirm.packages": QT_TRANSLATE_NOOP("Toolkit", "Packages"),
    "confirm.fallback": QT_TRANSLATE_NOOP("Toolkit", "Used when the first is not available"),
    "confirm.version": QT_TRANSLATE_NOOP("Toolkit", "Version"),
    "confirm.file": QT_TRANSLATE_NOOP("Toolkit", "File"),
    "confirm.size": QT_TRANSLATE_NOOP("Toolkit", "Size (MB)"),
    "confirm.from": QT_TRANSLATE_NOOP("Toolkit", "Published by"),
    "confirm.url": QT_TRANSLATE_NOOP("Toolkit", "Address"),
    "confirm.sha256": QT_TRANSLATE_NOOP("Toolkit", "SHA-256 (checked)"),
    "confirm.fingerprint": QT_TRANSLATE_NOOP("Toolkit", "Signing key fingerprint (checked)"),
    "confirm.repository": QT_TRANSLATE_NOOP("Toolkit", "Repository that will be added"),
    "confirm.notes": QT_TRANSLATE_NOOP("Toolkit", "Publisher notes"),
    "confirm.script": QT_TRANSLATE_NOOP("Toolkit", "The publisher's script, which runs as administrator"),

    "details.sources": QT_TRANSLATE_NOOP("Toolkit", "Install from"),
    "details.category": QT_TRANSLATE_NOOP("Toolkit", "Category"),
    "details.permissions": QT_TRANSLATE_NOOP("Toolkit", "Needs"),
    "details.perm_admin": QT_TRANSLATE_NOOP("Toolkit", "administrator rights"),
    "details.perm_user": QT_TRANSLATE_NOOP("Toolkit", "no administrator rights"),
    "details.data": QT_TRANSLATE_NOOP("Toolkit", "Your own data (never removed by the toolkit)"),
    "details.terminal": QT_TRANSLATE_NOOP("Toolkit", "A command-line program: use it in a terminal."),

    "notify.queued": QT_TRANSLATE_NOOP("Toolkit", "Added to tasks: {name}"),
    "notify.succeeded": QT_TRANSLATE_NOOP("Toolkit", "Finished: {name}"),
    "notify.failed": QT_TRANSLATE_NOOP("Toolkit", "Failed: {name}. See Tasks for details."),
    "notify.cancelled": QT_TRANSLATE_NOOP("Toolkit", "Cancelled: {name}"),
    "notify.preparing": QT_TRANSLATE_NOOP("Toolkit", "Preparing: {name}…"),
    "notify.opened": QT_TRANSLATE_NOOP("Toolkit", "Opening {name}…"),

    "close.admin": QT_TRANSLATE_NOOP("Toolkit", "An administrator step is still running. Closing now could leave the system half changed, so wait until it finishes."),
    "close.tasks": QT_TRANSLATE_NOOP("Toolkit", "Tasks are still running or waiting. Cancel them and close?"),
    "root.refused": QT_TRANSLATE_NOOP("Toolkit", "Do not start Linux Toolkit as root. Start it as your normal user; it asks for a password only when needed."),

    "error.title": QT_TRANSLATE_NOOP("Toolkit", "Something went wrong"),
    "error.unexpected": QT_TRANSLATE_NOOP("Toolkit", "Unexpected error: {reason}"),
    "error.unsupported_operation": QT_TRANSLATE_NOOP("Toolkit", "{provider} does not support this operation ({operation})."),
    "error.provider_unavailable": QT_TRANSLATE_NOOP("Toolkit", "The package source {provider} is not available on this computer."),
    "error.query_failed": QT_TRANSLATE_NOOP("Toolkit", "{provider} did not answer (code {returncode})."),
    "error.invalid_package": QT_TRANSLATE_NOOP("Toolkit", "Not a valid package name: {name}"),
    "error.invalid_query": QT_TRANSLATE_NOOP("Toolkit", "Use letters, digits, spaces, dots and dashes in the search."),
    "error.not_installed": QT_TRANSLATE_NOOP("Toolkit", "{name} is not installed."),
    "error.website_only": QT_TRANSLATE_NOOP("Toolkit", "{name} has no package here; see its website."),
    "error.wrong_architecture": QT_TRANSLATE_NOOP("Toolkit", "{name} is not published for this processor."),
    "error.wrong_distribution": QT_TRANSLATE_NOOP("Toolkit", "{name} is not offered for this distribution."),
    "error.needs_flatpak": QT_TRANSLATE_NOOP("Toolkit", "{name} needs Flatpak, which is not installed."),
    "error.recipe_unavailable": QT_TRANSLATE_NOOP("Toolkit", "{name} cannot be installed on this system."),
    "error.lookup_failed": QT_TRANSLATE_NOOP("Toolkit", "Could not look up {name}: {reason}"),
    "error.no_package_here": QT_TRANSLATE_NOOP("Toolkit", "The publisher of {name} has no checked package for this system: {url}"),
    "error.no_elevation": QT_TRANSLATE_NOOP("Toolkit", "There is no way to ask for administrator rights (pkexec and sudo are missing)."),
    "error.launch_failed": QT_TRANSLATE_NOOP("Toolkit", "The program could not be started: {reason}"),
    "error.cannot_launch": QT_TRANSLATE_NOOP("Toolkit", "No way to start {name} was found."),
    "error.already_queued": QT_TRANSLATE_NOOP("Toolkit", "{name} already has a task waiting or running."),
    "error.empty_plan": QT_TRANSLATE_NOOP("Toolkit", "There is nothing to run."),
    "error.component_missing": QT_TRANSLATE_NOOP("Toolkit", "A part of the toolkit is missing from this copy: {name}"),
    "error.catalog_invalid": QT_TRANSLATE_NOOP("Toolkit", "The software catalog is damaged: {reason}"),
    "error.qgis_method_unavailable": QT_TRANSLATE_NOOP("Toolkit", "That way of installing QGIS is not available here."),
    "error.generic": QT_TRANSLATE_NOOP("Toolkit", "Error: {code}"),
}


def t(key: str, **params) -> str:
    text = QCoreApplication.translate(CONTEXT, TEXTS[key])
    return text.format(**params) if params else text


def error_text(exc) -> str:
    """The user's sentence for a ToolkitError (or any other exception)."""
    code = getattr(exc, "code", None)
    if code is None:
        return t("error.unexpected", reason=str(exc))
    key = "error." + code
    if key in TEXTS:
        try:
            return t(key, **exc.params)
        except (KeyError, IndexError):
            pass
    return t("error.generic", code=str(exc))
