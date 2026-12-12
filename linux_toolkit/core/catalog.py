"""The software catalog: data only. It names packages and built-in recipes; it can never carry a command."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import jsonschema

from . import paths
from .errors import ToolkitError

CATALOG_DIR = paths.PACKAGE_ROOT / "catalog"


@dataclass(frozen=True)
class Application:
    id: str
    data: dict

    def text(self, key: str, language: str) -> str:
        value = self.data[key]
        return value.get(language[:2]) or value["en"]

    @property
    def category(self) -> str:
        return self.data["category"]

    @property
    def sources(self) -> list:
        return self.data["installation_sources"]


@dataclass(frozen=True)
class Catalog:
    applications: dict
    categories: list

    def get(self, app_id: str) -> Application:
        try:
            return self.applications[app_id]
        except KeyError:
            raise ToolkitError("unknown_application", name=app_id) from None

    def search(self, needle: str = "", category: Optional[str] = None, language: str = "en") -> list:
        words = needle.casefold().split()
        out = []
        for app in self.applications.values():
            if category and app.category != category:
                continue
            haystack = " ".join([app.id, *app.data["name"].values(), *app.data["description"].values()]).casefold()
            if all(w in haystack for w in words):
                out.append(app)
        return sorted(out, key=lambda a: a.text("name", language).casefold())


def load(directory: Path = CATALOG_DIR, recipes: Optional[set] = None) -> Catalog:
    """Read and check the catalog. ``recipes``: the recipe ids that exist; any other recipe name is refused."""
    try:
        read = {n: json.loads((directory / f"{n}.json").read_text(encoding="utf-8"))
                for n in ("applications", "categories", "schema")}
        jsonschema.validate(read["applications"], read["schema"])
        category_schema = {"$defs": read["schema"]["$defs"], "type": "array", "items": {"$ref": "#/$defs/category"}}
        jsonschema.validate(read["categories"]["categories"], category_schema)
    except (OSError, ValueError, jsonschema.ValidationError, KeyError) as exc:
        raise ToolkitError("catalog_invalid", reason=str(getattr(exc, "message", exc))) from exc
    categories = read["categories"]["categories"]
    known = {c["id"] for c in categories}
    applications: dict = {}
    for entry in read["applications"]["applications"]:
        i = entry["id"]
        problem = None
        if i in applications:
            problem = "appears twice"
        elif entry["category"] not in known:
            problem = f"unknown category {entry['category']}"
        elif recipes is not None and any(s["type"] == "recipe" and s["recipe"] not in recipes
                                         for s in entry["installation_sources"]):
            problem = "names a recipe that does not exist"
        if problem:
            raise ToolkitError("catalog_invalid", reason=f"{i}: {problem}")
        applications[i] = Application(i, entry)
    for app in applications.values():
        missing = [d for d in app.data["dependencies"] if d not in applications]
        if missing:
            raise ToolkitError("catalog_invalid", reason=f"{app.id}: unknown dependency {missing[0]}")
    return Catalog(applications, categories)
