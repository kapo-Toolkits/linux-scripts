"""One provider per package system. A provider builds plans and reads state; it never runs a change itself."""
from __future__ import annotations

from .apk import ApkProvider
from .appimage import AppImageProvider
from .apt import AptProvider
from .base import Package, Provider, SearchResult
from .dnf import DnfProvider
from .flatpak import FlatpakProvider
from .pacman import PacmanProvider
from .pkg import PkgProvider
from .pkg_add import PkgAddProvider
from .snap import SnapProvider
from .zypper import ZypperProvider

PROVIDER_CLASSES = (AptProvider, DnfProvider, PacmanProvider, ZypperProvider, ApkProvider, PkgProvider,
                    PkgAddProvider, FlatpakProvider,
                    SnapProvider, AppImageProvider)


def create_providers(system, capture=None) -> dict:
    """{id: provider} for every package system the toolkit knows; ask is_available() before using one."""
    return {cls.id: cls(system, capture) if capture else cls(system) for cls in PROVIDER_CLASSES}


__all__ = ["Package", "Provider", "SearchResult", "create_providers", "PROVIDER_CLASSES"]
