"""Out-of-process plugins (ARCHITECTURE §9.1, §9.3, §9.4): third-party code never runs inside the
backend. Each installed plugin is a folder `<plugins_dir>/<id>/` with a `plugin.toml`; the host
starts its `[backend] command` with a local port and a token scoped to the permissions accepted at
install, proxies `/api/p/<id>/*` to it and checks every Platform API call (`/plugin-api/v1`)
against the manifest."""

import asyncio
import contextlib
import fnmatch
import json
import logging
import os
import re
import secrets
import socket
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend.api.deps import require_client_api_key
from shared.plugins import PLATFORM_API, LLMUnavailable, WorkerUnavailable

logger = logging.getLogger("plugins.runtime")

ID = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,63}$")
KEY = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
SDK_DIR = Path(__file__).resolve().parents[4] / "sdk" / "python"
# Environment a plugin process inherits: nothing else (no secrets, no tokens of other plugins).
ENV_KEPT = ("PATH", "LANG", "LC_ALL", "TZ", "SYSTEMROOT")
MAX_BODY = 20 * 1024 * 1024
EVENTS_KEPT = 500


class ManifestInvalid(ValueError):
    pass


@dataclass(frozen=True)
class Manifest:
    id: str
    name: str
    version: str
    platform_api: str
    permissions: tuple[str, ...]
    command: tuple[str, ...]
    worker_tasks: tuple[str, ...] = ()
    ui_kind: str = "declarative"
    description: str = ""

    @property
    def api_prefix(self) -> str:
        return f"/api/p/{self.id}"


def read_manifest(folder: Path) -> Manifest:
    try:
        data = tomllib.loads((folder / "plugin.toml").read_text())
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ManifestInvalid(f"plugin.toml ilegível: {e}") from e
    plugin_id = str(data.get("id") or "")
    if not ID.match(plugin_id):
        raise ManifestInvalid(f"id inválido: {plugin_id!r}")
    if plugin_id.startswith("solumia."):
        raise ManifestInvalid("o prefixo solumia. é dos plugins oficiais")
    spec = str(data.get("platform_api") or "")
    if not supports(spec, PLATFORM_API):
        raise ManifestInvalid(f"Platform API {spec!r} não inclui a v{PLATFORM_API}")
    backend = data.get("backend") or {}
    command = backend.get("command") or []
    if not isinstance(command, list) or not command:
        raise ManifestInvalid("[backend] command é obrigatório")
    permissions = data.get("permissions") or []
    for permission in permissions:
        if not valid_permission(str(permission)):
            raise ManifestInvalid(f"permissão desconhecida: {permission!r}")
    worker = data.get("worker") or {}
    ui = data.get("ui") or {}
    return Manifest(
        id=plugin_id,
        name=str(data.get("name") or plugin_id),
        version=str(data.get("version") or "0.0.0"),
        platform_api=spec,
        permissions=tuple(str(p) for p in permissions),
        command=tuple(str(c) for c in command),
        worker_tasks=tuple(str(t) for t in worker.get("tasks") or []),
        ui_kind=str(ui.get("kind") or "declarative"),
        description=str(data.get("description") or ""),
    )


def supports(spec: str, version: int) -> bool:
    """`>=1,<2` style ranges of the Platform API major version."""
    if not spec.strip():
        return False
    for part in spec.split(","):
        match = re.match(r"^\s*(>=|<=|==|>|<)\s*(\d+)\s*$", part)
        if match is None:
            return False
        if not _compare(version, match.group(1), int(match.group(2))):
            return False
    return True


def _compare(version: int, op: str, other: int) -> bool:
    if op == ">=":
        return version >= other
    if op == "<=":
        return version <= other
    if op == ">":
        return version > other
    if op == "<":
        return version < other
    return version == other


PERMISSION_KINDS = (
    "llm.chat",
    "storage",
    "notes.read",
    "notes.write",
    "events.publish",
    "events.subscribe",
    "worker",
    "net",
)


def valid_permission(permission: str) -> bool:
    kind = permission.split(":", 1)[0]
    return kind in PERMISSION_KINDS


def allows(permissions: tuple[str, ...], kind: str, scope: str = "") -> bool:
    """`notes.read:Saude/` allows notes under `Saude/`; `events.publish:health.*` is a glob;
    a permission without scope allows everything of its kind."""
    for permission in permissions:
        name, _, allowed = permission.partition(":")
        if name != kind:
            continue
        if not allowed:
            return True
        if kind.startswith("notes.") and scope.startswith(allowed):
            return True
        if fnmatch.fnmatchcase(scope, allowed):
            return True
    return False


@dataclass
class Running:
    manifest: Manifest
    folder: Path
    data_dir: Path
    token: str
    port: int = 0
    process: asyncio.subprocess.Process | None = None
    stopping: bool = False
    restarts: int = 0
    log: list[str] = field(default_factory=list)


@dataclass
class Event:
    seq: int
    topic: str
    source: str
    data: Any


class Runtime:
    """Installed out-of-process plugins: processes, tokens and the event bus."""

    def __init__(self, plugins_dir: str, api_url: str, host: Any) -> None:
        self.root = Path(plugins_dir).expanduser()
        self.installed_dir = self.root / "installed"
        self.data_root = self.root / "data"
        self.api_url = api_url
        self.host = host
        self.plugins: dict[str, Running] = {}
        self.by_token: dict[str, Running] = {}
        self.events: list[Event] = []
        self._seq = 0
        self._supervisors: dict[str, asyncio.Task[None]] = {}

    # installed plugins

    def scan(self) -> list[Manifest]:
        """Reads the manifests of the installed plugins (enabled or not)."""
        found: list[Manifest] = []
        if not self.installed_dir.is_dir():
            return found
        for folder in sorted(self.installed_dir.iterdir()):
            if not folder.is_dir():
                continue
            try:
                found.append(read_manifest(folder))
            except ManifestInvalid as e:
                logger.error("Plugin em %s ignorado: %s", folder, e)
        return found

    def enabled(self) -> set[str]:
        file = self.root / "enabled.json"
        if not file.is_file():
            return set()
        return set(json.loads(file.read_text()))

    def set_enabled(self, plugin_id: str, on: bool) -> None:
        ids = self.enabled()
        if on:
            ids.add(plugin_id)
        else:
            ids.discard(plugin_id)
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "enabled.json").write_text(json.dumps(sorted(ids)))

    # processes

    async def start_all(self) -> None:
        on = self.enabled()
        for manifest in self.scan():
            if manifest.id in on:
                await self.start(manifest)

    async def start(self, manifest: Manifest) -> Running:
        if manifest.id in self.plugins:
            await self.stop(manifest.id)
        folder = self.installed_dir / manifest.id
        data_dir = self.data_root / manifest.id
        data_dir.mkdir(parents=True, exist_ok=True)
        running = Running(manifest, folder, data_dir, secrets.token_urlsafe(32))
        self.plugins[manifest.id] = running
        self.by_token[running.token] = running
        self._supervisors[manifest.id] = asyncio.create_task(self._supervise(running))
        return running

    async def stop(self, plugin_id: str) -> None:
        running = self.plugins.pop(plugin_id, None)
        if running is None:
            return
        running.stopping = True
        self.by_token.pop(running.token, None)
        supervisor = self._supervisors.pop(plugin_id, None)
        if supervisor is not None:
            supervisor.cancel()
        await _terminate(running.process)

    async def stop_all(self) -> None:
        for plugin_id in list(self.plugins):
            await self.stop(plugin_id)

    async def _supervise(self, running: Running) -> None:
        """Keeps the process up: restarts with backoff (up to 30 s) when it dies."""
        delay = 1.0
        while not running.stopping:
            running.port = free_port()
            try:
                running.process = await asyncio.create_subprocess_exec(
                    *running.manifest.command,
                    cwd=str(running.folder),
                    env=self._env(running),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                )
            except OSError as e:
                running.log.append(f"não iniciou: {e}")
                logger.error("Plugin %s não iniciou: %s", running.manifest.id, e)
                return
            await self._read_output(running)
            code = await running.process.wait()
            if running.stopping:
                return
            running.restarts += 1
            logger.warning(
                "Plugin %s saiu (%s); reinicia em %.0f s", running.manifest.id, code, delay
            )
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30.0)

    async def _read_output(self, running: Running) -> None:
        process = running.process
        if process is None or process.stdout is None:
            return
        async for raw in process.stdout:
            line = raw.decode(errors="replace").rstrip()
            running.log.append(line)
            del running.log[:-200]

    def _env(self, running: Running) -> dict[str, str]:
        env: dict[str, str] = {}
        for name in ENV_KEPT:
            if name in os.environ:
                env[name] = os.environ[name]
        env["SOLUMIA_PLUGIN_ID"] = running.manifest.id
        env["SOLUMIA_PORT"] = str(running.port)
        env["SOLUMIA_TOKEN"] = running.token
        env["SOLUMIA_API"] = f"{self.api_url}/plugin-api/v1"
        env["SOLUMIA_DATA"] = str(running.data_dir)
        # Python plugins import the SDK without installing it
        env["PYTHONPATH"] = str(SDK_DIR)
        env["HOME"] = str(running.data_dir)
        return env

    async def wait_ready(self, plugin_id: str, timeout_s: float = 10) -> bool:
        """True when the plugin answers on its port (used by tests and the store)."""
        deadline = asyncio.get_running_loop().time() + timeout_s
        while asyncio.get_running_loop().time() < deadline:
            running = self.plugins.get(plugin_id)
            if running is not None and running.port and _port_open(running.port):
                return True
            await asyncio.sleep(0.1)
        return False

    # events

    def publish(self, source: str, topic: str, data: Any) -> Event:
        self._seq += 1
        event = Event(self._seq, topic, source, data)
        self.events.append(event)
        del self.events[:-EVENTS_KEPT]
        return event

    def since(self, seq: int, permissions: tuple[str, ...]) -> list[Event]:
        found: list[Event] = []
        for event in self.events:
            if event.seq > seq and allows(permissions, "events.subscribe", event.topic):
                found.append(event)
        return found


async def _terminate(process: asyncio.subprocess.Process | None) -> None:
    if process is None or process.returncode is not None:
        return
    process.terminate()
    try:
        await asyncio.wait_for(process.wait(), 5)
    except TimeoutError:
        process.kill()
        await process.wait()


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


def _port_open(port: int) -> bool:
    with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), 0.2):
        return True
    return False


def get_runtime(request: Request) -> Runtime:
    runtime: Runtime = request.app.state.plugin_runtime
    return runtime


RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


# --- proxy: the app reaches a plugin at /api/p/<id>/* with the normal client authentication ---

proxy_router = APIRouter(prefix="/api/p", dependencies=[Depends(require_client_api_key)])

HOP_HEADERS = {"host", "content-length", "connection", "authorization", "transfer-encoding"}


@proxy_router.api_route(
    "/{plugin_id}/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"]
)
async def proxy(plugin_id: str, path: str, request: Request, runtime: RuntimeDep) -> Response:
    running = runtime.plugins.get(plugin_id)
    if running is None or not running.port:
        raise HTTPException(404, "Plugin não instalado ou desligado")
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(413, "Corpo grande demais")
    headers: dict[str, str] = {}
    for name, value in request.headers.items():
        if name.lower() not in HOP_HEADERS:
            headers[name] = value
    url = f"http://127.0.0.1:{running.port}/{path}"
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            answer = await client.request(
                request.method, url, params=request.query_params, content=body, headers=headers
            )
    except httpx.HTTPError as e:
        raise HTTPException(502, f"O plugin não respondeu: {e}") from e
    kept: dict[str, str] = {}
    for name, value in answer.headers.items():
        if name.lower() not in HOP_HEADERS and name.lower() != "content-encoding":
            kept[name] = value
    return Response(answer.content, answer.status_code, kept)


# --- Platform API v1: the only door into the platform for out-of-process plugins ---

api_router = APIRouter(prefix="/plugin-api/v1", tags=["plugin-api"])


def get_caller(request: Request, runtime: RuntimeDep) -> Running:
    auth = request.headers.get("authorization", "")
    token = auth.removeprefix("Bearer ").strip()
    running = runtime.by_token.get(token)
    if not token or running is None:
        raise HTTPException(401, "Token de plugin inválido")
    return running


CallerDep = Annotated[Running, Depends(get_caller)]


def need(caller: Running, kind: str, scope: str = "") -> None:
    if not allows(caller.manifest.permissions, kind, scope):
        label = f"{kind}:{scope}" if scope else kind
        raise HTTPException(403, f"Permissão não concedida: {label}")


class ChatInput(BaseModel):
    messages: list[dict[str, Any]] = Field(min_length=1, max_length=200)
    think: bool = True
    max_tokens: int | None = Field(None, ge=1, le=32000)


@api_router.get("/me")
def me(caller: CallerDep) -> Any:
    m = caller.manifest
    return {"id": m.id, "version": m.version, "permissions": list(m.permissions)}


@api_router.post("/llm/chat")
async def llm_chat(body: ChatInput, caller: CallerDep, runtime: RuntimeDep) -> Any:
    need(caller, "llm.chat")
    origin = f"Plugin {caller.manifest.name}"
    chat = runtime.host.chat(origin, think=body.think, max_tokens=body.max_tokens)
    try:
        text = await chat(body.messages)
    except LLMUnavailable as e:
        raise HTTPException(503, str(e)) from e
    return {"content": text}


@api_router.get("/notes")
def notes_list(request: Request, caller: CallerDep, q: str = "") -> Any:
    found: list[dict[str, Any]] = []
    for note in request.app.state.cofre.list_all(q):
        if allows(caller.manifest.permissions, "notes.read", _folder(note)):
            found.append(note)
    return found


@api_router.get("/notes/{note_id:path}")
def notes_get(note_id: str, request: Request, caller: CallerDep) -> Any:
    try:
        note: dict[str, Any] = request.app.state.cofre.obter(note_id)
    except Exception as e:
        raise HTTPException(404, "Nota não encontrada") from e
    need(caller, "notes.read", _folder(note))
    return note


class NoteInput(BaseModel):
    titulo: str = Field(min_length=1, max_length=200)
    tipo: str = "nota"
    pasta: str = ""
    corpo: str = Field("", max_length=200_000)
    tags: list[str] = []


@api_router.post("/notes")
def notes_create(body: NoteInput, request: Request, caller: CallerDep) -> Any:
    need(caller, "notes.write", _folder({"pasta": body.pasta}))
    try:
        return request.app.state.cofre.criar(body.model_dump())
    except Exception as e:
        raise HTTPException(409, str(e)) from e


def _folder(note: dict[str, Any]) -> str:
    folder = str(note.get("pasta") or "")
    return folder + "/" if folder else ""


@api_router.get("/storage/{key}")
def storage_get(key: str, caller: CallerDep) -> Any:
    need(caller, "storage")
    file = _kv_file(caller, key)
    if not file.is_file():
        raise HTTPException(404, "Chave não encontrada")
    return json.loads(file.read_text())


@api_router.put("/storage/{key}")
async def storage_put(key: str, request: Request, caller: CallerDep) -> Any:
    need(caller, "storage")
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(413, "Valor grande demais")
    try:
        value = json.loads(body or b"null")
    except json.JSONDecodeError as e:
        raise HTTPException(422, "O valor deve ser JSON") from e
    file = _kv_file(caller, key)
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False))
    temporary.replace(file)
    return {"ok": True}


@api_router.delete("/storage/{key}")
def storage_delete(key: str, caller: CallerDep) -> Any:
    need(caller, "storage")
    _kv_file(caller, key).unlink(missing_ok=True)
    return {"ok": True}


def _kv_file(caller: Running, key: str) -> Path:
    if not KEY.match(key):
        raise HTTPException(422, "Chave inválida")
    return caller.data_dir / "kv" / f"{key}.json"


@api_router.post("/events/{topic}")
async def events_publish(
    topic: str, request: Request, caller: CallerDep, runtime: RuntimeDep
) -> Any:
    need(caller, "events.publish", topic)
    data = json.loads(await request.body() or b"null")
    event = runtime.publish(caller.manifest.id, topic, data)
    return {"seq": event.seq}


@api_router.get("/events")
def events_since(caller: CallerDep, runtime: RuntimeDep, since: int = 0) -> Any:
    found: list[dict[str, Any]] = []
    for event in runtime.since(since, caller.manifest.permissions):
        found.append(
            {"seq": event.seq, "topic": event.topic, "source": event.source, "data": event.data}
        )
    return found


class TaskInput(BaseModel):
    payload: dict[str, Any] = {}
    timeout_s: float = Field(120, gt=0, le=1800)


@api_router.post("/worker/{task}")
async def worker_task(task: str, body: TaskInput, caller: CallerDep, runtime: RuntimeDep) -> Any:
    need(caller, "worker", task)
    origin = f"Plugin {caller.manifest.name}"
    try:
        return await runtime.host.worker_task(task, body.payload, body.timeout_s, origin)
    except WorkerUnavailable as e:
        raise HTTPException(503, str(e)) from e
