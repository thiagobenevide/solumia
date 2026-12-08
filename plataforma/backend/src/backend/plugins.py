"""Plugin host of the backend (ARCHITECTURE §9): discovers the `solumia.plugins` entry points, runs
their setup with the Platform API (`BackendHost`), mounts their routes and starts their background
loops. The platform knows no module by name."""

import asyncio
import json
import logging
import re
import shutil
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI

from backend.api.deps import require_client_api_key, require_totp_recent
from backend.core.config import Settings
from backend.core.llm_model import ModelLLM
from backend.core.worker_registry import (
    WorkerDisconnected,
    WorkerRegistry,
    WorkerRespondedWithError,
)
from backend.files.rewrite import text_of_document
from backend.plugin_store import OfficialOn
from shared.claude_code import claude_json
from shared.plugins import (
    BACKEND_GROUP,
    Chat,
    LLMUnavailable,
    Plugin,
    WorkerUnavailable,
    discover,
    in_order,
)

logger = logging.getLogger("plugins")

NO_WORKER = "Nenhum worker conectado. Ligue o Worker no PC."


class BackendHost:
    """Platform API offered in-process to first-party plugins."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app
        self.settings: Settings = app.state.settings
        self.state = app.state
        self.registry: WorkerRegistry = app.state.worker_registry
        self.model_llm: ModelLLM = app.state.modelo_llm
        self._hooks: dict[str, list[Any]] = {}

    # hooks: what plugins share without importing each other

    def provide(self, hook: str, value: Any) -> None:
        self._hooks.setdefault(hook, []).append(value)

    def collect(self, hook: str) -> list[Any]:
        return list(self._hooks.get(hook, []))

    # LLM and worker

    def chat(
        self,
        origin: str,
        timeout: float | None = None,
        think: bool = True,
        max_tokens: int | None = None,
    ) -> Chat:
        """Chat through a worker with the model chosen in the app; the origin blocks switching the
        model while it answers. think=False turns reasoning off (answers in seconds)."""
        return _Chat(self, origin, timeout, think, max_tokens).send

    def json_local(self, chat: Chat) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
        """A `claude_json` request (prompt, system, schema) answered by the local LLM."""
        return _JsonLocal(chat).send

    def claude_json(self, origin: str) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
        """Claude Code (worker task `claude_json`, PC subscription); without a worker, this
        computer's `claude`. Never the Anthropic API."""
        return _ClaudeJson(self, origin).send

    def worker_connected(self) -> bool:
        return self.registry.pick_worker(None) is not None

    def claude_available(self) -> str | None:
        """None when Claude Code can run (worker or local `claude`), else the reason."""
        if self.worker_connected() or shutil.which("claude") is not None:
            return None
        return "Nenhum worker conectado. Ligue o Worker no PC (com o Claude Code logado)."

    async def worker_task(
        self,
        task: str,
        payload: dict[str, Any],
        timeout_s: float,
        origin: str,
        missing: str = NO_WORKER,
    ) -> dict[str, Any]:
        """Runs a worker task (`payload.task`); WorkerUnavailable when it cannot."""
        worker = self.registry.pick_worker(None)
        if worker is None:
            raise WorkerUnavailable(missing)
        try:
            return await self.registry.send_chat_request(
                worker, str(uuid4()), {**payload, "task": task}, timeout_s, origin
            )
        except TimeoutError as e:
            raise WorkerUnavailable("O worker não respondeu a tempo.") from e
        except (WorkerDisconnected, WorkerRespondedWithError) as e:
            raise WorkerUnavailable(str(e)) from e

    def on_worker_event(self, channel: str, listener: Callable[[dict[str, Any]], None]) -> None:
        self.registry.ouvintes[channel] = listener

    def measure_workers(self, meter: Callable[..., Any]) -> None:
        self.registry.to_measure = meter

    def describe_workers(self) -> Any:
        return self.registry.describe()

    # core services

    def document_text(self, file_id: str) -> str:
        return text_of_document(self.state.collection, file_id)


class _Chat:
    def __init__(
        self,
        host: BackendHost,
        origin: str,
        timeout: float | None,
        think: bool,
        max_tokens: int | None,
    ) -> None:
        self.host = host
        self.origin = origin
        self.timeout = timeout
        self.think = think
        self.max_tokens = max_tokens

    async def send(self, messages: list[dict[str, Any]]) -> str:
        host = self.host
        model = host.model_llm.atual or None
        worker = host.registry.pick_worker(model)
        if worker is None:
            raise LLMUnavailable("Nenhum worker de LLM conectado. Ligue o Worker no PC.")
        payload: dict[str, object] = {"messages": messages}
        if not self.think:
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        if self.max_tokens:
            payload["max_tokens"] = self.max_tokens
        if model:
            payload["model"] = model
        timeout = self.timeout or host.settings.chat_request_timeout_seconds
        try:
            answer = await host.registry.send_chat_request(
                worker, str(uuid4()), payload, timeout, self.origin
            )
        except TimeoutError as e:
            raise LLMUnavailable("O worker não respondeu a tempo.") from e
        except (WorkerDisconnected, WorkerRespondedWithError) as e:
            raise LLMUnavailable(str(e)) from e
        return str(answer["choices"][0]["message"]["content"]).strip()


class _JsonLocal:
    def __init__(self, chat: Chat) -> None:
        self.chat = chat

    async def send(self, request: dict[str, Any]) -> dict[str, Any]:
        system = (
            f"{request['sistema']}\n\nRespond ONLY with a valid JSON object in this schema:\n"
            f"{json.dumps(request['esquema'], ensure_ascii=False)}"
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": content_with_images(request)},
        ]
        try:
            answer = await self.chat(messages)
            try:
                return extract_json(answer)
            except ValueError:
                messages.append({"role": "assistant", "content": answer[:3000]})
                messages.append({"role": "user", "content": "Respond again ONLY with the JSON."})
                return extract_json(await self.chat(messages))
        except (LLMUnavailable, ValueError) as e:
            raise RuntimeError(str(e)) from e


class _ClaudeJson:
    def __init__(self, host: BackendHost, origin: str) -> None:
        self.host = host
        self.origin = origin

    async def send(self, request: dict[str, Any]) -> dict[str, Any]:
        limit = float(request.get("limite_s", 280))
        if not self.host.worker_connected():
            return await claude_json(
                str(request["prompt"]),
                str(request["sistema"]),
                request["esquema"],
                timeout_s=limit,
                effort=str(request.get("effort") or "high"),
                tools=str(request.get("ferramentas") or ""),
                images=request.get("imagens"),
            )
        try:
            return await self.host.worker_task("claude_json", request, limit + 30, self.origin)
        except WorkerUnavailable as e:
            raise RuntimeError(str(e)) from e


def extract_json(answer: str) -> dict[str, Any]:
    """First JSON object of the answer (ignores <think>, fences and surrounding text)."""
    text = re.sub(r"<think>.*?</think>", "", answer, flags=re.DOTALL)
    start = text.find("{")
    if start < 0:
        raise ValueError("A IA não devolveu JSON.")
    try:
        data, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as e:
        raise ValueError(f"A IA devolveu um JSON inválido: {e.msg}.") from e
    if not isinstance(data, dict):
        raise ValueError("A IA não devolveu um objeto JSON.")
    return data


def content_with_images(request: dict[str, Any]) -> Any:
    """Plain prompt, or OpenAI-style parts with the images (`imagens`) for a vision model."""
    images = request.get("imagens") or []
    if not images:
        return str(request["prompt"])
    parts: list[dict[str, Any]] = [{"type": "text", "text": str(request["prompt"])}]
    for image in images:
        url = f"data:{image.get('tipo') or 'image/jpeg'};base64,{image['base64']}"
        parts.append({"type": "image_url", "image_url": {"url": url}})
    return parts


def load_plugins(app: FastAPI, host: BackendHost) -> list[Plugin]:
    """Discovers the plugins, runs their setup in dependency order and mounts their routes."""
    app.state.plugin_host = host
    plugins = in_order(discover(BACKEND_GROUP))
    loaded: list[Plugin] = []
    for plugin in plugins:
        try:
            plugin.setup(host)
        except Exception:
            logger.exception("Plugin %s falhou no setup; fica desligado", plugin.id)
            continue
        loaded.append(plugin)
    for plugin in loaded:
        if plugin.ready is not None:
            plugin.ready(host)
        for route in plugin.routes:
            dependencies = [Depends(require_client_api_key), Depends(OfficialOn(plugin.id))]
            if route.totp:
                dependencies.append(Depends(require_totp_recent))
            app.include_router(route.router, prefix=route.prefix, dependencies=dependencies)
    app.state.plugins = loaded
    logger.info("Plugins: %s", ", ".join(p.id for p in loaded) or "nenhum")
    return loaded


def start_background(app: FastAPI) -> list[asyncio.Task[None]]:
    """Starts the background loops of the loaded plugins."""
    host: BackendHost = app.state.plugin_host
    tasks: list[asyncio.Task[None]] = []
    for plugin in app.state.plugins:
        if plugin.background is None:
            continue
        coroutines: list[Coroutine[Any, Any, None]] = list(plugin.background(host))
        for coroutine in coroutines:
            tasks.append(asyncio.create_task(coroutine))
    return tasks
