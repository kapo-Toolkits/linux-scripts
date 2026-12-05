"""What every page needs, built once and handed around."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

from ..core import catalog, paths
from ..core import platform as system_platform
from ..core.application_manager import ApplicationManager
from ..core.history import History
from ..core.settings import Settings
from ..core.task_manager import TaskManager
from ..integrations.qgis import QgisIntegration
from ..integrations.recipes import IDS, Recipes
from ..providers import create_providers


class TaskBridge(QObject):
    """The task thread's news, delivered as a Qt signal."""
    changed = Signal(object, object)            # task, new output line or None

    def __init__(self, tasks: TaskManager):
        super().__init__()
        tasks.listeners.append(self.changed.emit)


@dataclass
class Context:
    settings: Settings
    system: object
    providers: dict
    manager: ApplicationManager
    qgis: QgisIntegration
    history: History
    tasks: TaskManager
    bridge: TaskBridge

    @property
    def catalog(self):
        return self.manager.catalog


def build(settings=None, system=None, providers=None, recipes=None, tasks=None, history=None) -> Context:
    settings = settings or Settings()
    system = system or system_platform.detect()
    providers = providers or create_providers(system)
    recipes = recipes or Recipes(system)
    manager = ApplicationManager(system, catalog.load(recipes=set(IDS)), providers, recipes)
    history = history or History(paths.state_dir() / "history.sqlite3")
    tasks = tasks or TaskManager(history)
    return Context(settings, system, providers, manager, QgisIntegration(manager), history, tasks, TaskBridge(tasks))
