"""Plugin contract (ARCHITECTURE §9): what a module declares so the platform can mount it without
knowing it by name.

A first-party plugin is a Python package that exposes a `Plugin` through the `solumia.plugins`
entry point group (backend) and, if it has worker tasks, a `WorkerPlugin` through
`solumia.worker_plugins`. The host (backend or worker) discovers them, calls `setup` with a `Host`
and mounts the routes. Plugins never import `backend.*`, `worker.*` or each other: what they need
from the platform comes through the `Host`, and what they share comes through hooks.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Coroutine, Iterable
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Any, Protocol

PLATFORM_API = 1
BACKEND_GROUP = "solumia.plugins"
WORKER_GROUP = "solumia.worker_plugins"

logger = logging.getLogger("plugins")

Chat = Callable[[list[dict[str, Any]]], Awaitable[str]]


class LLMUnavailable(Exception):
    """The platform chat could not answer (no worker, timeout, worker error)."""


class WorkerUnavailable(RuntimeError):
    """A worker task could not run (no worker, timeout, worker error)."""


@dataclass(frozen=True)
class Route:
    router: Any  # fastapi.APIRouter (shared does not depend on FastAPI)
    prefix: str = ""
    # PC commands: besides the token, a recent Authenticator code.
    totp: bool = False


class Host(Protocol):
    """What the backend offers a plugin (Platform API, in-process)."""

    settings: Any
    # Shared FastAPI state: a plugin keeps its services here under its own names.
    state: Any

    def chat(
        self,
        origin: str,
        timeout: float | None = None,
        think: bool = True,
        max_tokens: int | None = None,
    ) -> Chat: ...

    def json_local(self, chat: Chat) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]: ...

    def claude_json(self, origin: str) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]: ...

    async def worker_task(
        self,
        task: str,
        payload: dict[str, Any],
        timeout_s: float,
        origin: str,
        missing: str = ...,
    ) -> dict[str, Any]: ...

    def worker_connected(self) -> bool: ...

    def claude_available(self) -> str | None: ...

    def measure_workers(self, meter: Callable[..., Any]) -> None: ...

    def describe_workers(self) -> Any: ...

    def document_text(self, file_id: str) -> str: ...

    def on_worker_event(self, channel: str, listener: Callable[[dict[str, Any]], None]) -> None: ...

    def provide(self, hook: str, value: Any) -> None: ...

    def collect(self, hook: str) -> list[Any]: ...


Setup = Callable[[Host], None]
Background = Callable[[Host], Iterable[Coroutine[Any, Any, None]]]


@dataclass(frozen=True)
class Plugin:
    id: str
    name: str
    setup: Setup
    routes: tuple[Route, ...] = ()
    # Plugins whose setup must run first (only when this one reads their state at setup).
    requires: tuple[str, ...] = ()
    background: Background | None = None
    # Runs after every setup: to read what other plugins `provide` (hooks).
    ready: Setup | None = None
    platform_api: int = PLATFORM_API


WorkerHandler = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class WorkerContext:
    """What the worker offers a plugin: its settings and a way to push events to the backend
    (`WorkerEvent` of a channel, received by `Host.on_worker_event`)."""

    settings: Any
    emit: Callable[[str, dict[str, Any]], Awaitable[None]]


@dataclass(frozen=True)
class WorkerPlugin:
    """Worker side of a plugin: `build` receives the worker context and returns the handler of the
    declared tasks."""

    id: str
    tasks: frozenset[str]
    build: Callable[[WorkerContext], WorkerHandler]
    platform_api: int = PLATFORM_API


def discover(group: str) -> list[Any]:
    """Loads every plugin of an entry point group; one that fails to load is logged and skipped."""
    found: list[Any] = []
    for point in entry_points(group=group):
        try:
            plugin = point.load()
        except Exception:
            logger.exception("Plugin %s não carregou", point.name)
            continue
        if plugin.platform_api != PLATFORM_API:
            logger.error("Plugin %s pede a Platform API %s", plugin.id, plugin.platform_api)
            continue
        found.append(plugin)
    found.sort(key=_plugin_id)
    return found


def _plugin_id(plugin: Any) -> str:
    return str(plugin.id)


def in_order(plugins: list[Plugin]) -> list[Plugin]:
    """Plugins in setup order: each one after the ones it `requires`; missing ones are ignored."""
    by_id: dict[str, Plugin] = {}
    for plugin in plugins:
        by_id[plugin.id] = plugin
    ordered: list[Plugin] = []
    done: set[str] = set()
    for plugin in plugins:
        _visit(plugin, by_id, done, set(), ordered)
    return ordered


def _visit(
    plugin: Plugin, by_id: dict[str, Plugin], done: set[str], path: set[str], out: list[Plugin]
) -> None:
    if plugin.id in done:
        return
    if plugin.id in path:
        raise ValueError(f"Dependência circular entre plugins: {sorted(path)}")
    path.add(plugin.id)
    for required in plugin.requires:
        if required in by_id:
            _visit(by_id[required], by_id, done, path, out)
    path.discard(plugin.id)
    done.add(plugin.id)
    out.append(plugin)
