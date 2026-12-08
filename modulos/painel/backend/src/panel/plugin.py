"""Panel (Dashboard + Nagger) as a platform plugin, at `/api/painel`.

It reads the other plugins only through hooks: `tasks` (a board with list_all/criar/mover),
`actions` (what the chat can create) and `alerts` (extra reminders)."""

import asyncio
import base64
import socket
from collections.abc import Coroutine, Iterator
from pathlib import Path
from typing import Any

from panel.api import Sources, Voice, router
from panel.meter import Meter
from panel.nagger import Nagger
from panel.notifier import Notifier
from shared.plugins import Host, LLMUnavailable, Plugin, Route, WorkerUnavailable

NO_ROUTINES = "O módulo Rotinas não está instalado."


def setup(host: Host) -> None:
    settings = host.settings
    state = host.state
    state.nagger = Nagger(settings.painel_dir, settings.painel_fuso)
    tasks = Tasks(host)
    vault = state.cofre
    state.painel_fontes = Sources(
        tarefas=tasks.list_all,
        buscar_notas=vault.list_all,
        ler_nota=vault.obter,
        criar_nota=vault.criar,
        criar_tarefa=tasks.criar,
        mover_tarefa=tasks.mover,
    )
    state.medidor = Meter(settings.painel_dir)
    host.measure_workers(state.medidor.registrar)
    state.painel_workers = host.describe_workers
    # Nagger (text and voice): no reasoning and a token cap, to answer in seconds; short answers
    # come back (and start being spoken) sooner, and actions still fit.
    state.painel_llms = {"local": host.chat("Painel", think=False, max_tokens=1024)}
    speech = Speech(host)
    state.painel_voz = Voice(speech.transcribe, speech.speak)
    state.painel_pc = Pc(host).run


def ready(host: Host) -> None:
    modules: dict[str, Any] = {}
    for actions in host.collect("actions"):
        modules.update(actions)
    host.state.painel_fontes.modulos = modules


class Tasks:
    """The board offered by another plugin (hook `tasks`), read at call time."""

    def __init__(self, host: Host) -> None:
        self.host = host

    def _board(self) -> Any:
        boards = self.host.collect("tasks")
        if not boards:
            return None
        return boards[0]

    def list_all(self) -> list[dict[str, Any]]:
        board = self._board()
        if board is None:
            return []
        result: list[dict[str, Any]] = board.list_all()
        return result

    def criar(self, *args: Any, **kwargs: Any) -> Any:
        board = self._board()
        if board is None:
            raise RuntimeError(NO_ROUTINES)
        return board.criar(*args, **kwargs)

    def mover(self, *args: Any, **kwargs: Any) -> Any:
        board = self._board()
        if board is None:
            raise RuntimeError(NO_ROUTINES)
        return board.mover(*args, **kwargs)


class Alerts:
    def __init__(self, host: Host) -> None:
        self.host = host

    def all(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for provider in self.host.collect("alerts"):
            found += provider()
        return found


class Speech:
    """Nagger transcription and speech as worker tasks."""

    def __init__(self, host: Host) -> None:
        self.host = host

    async def _task(self, name: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return await self.host.worker_task(
                name,
                payload,
                self.host.settings.chat_request_timeout_seconds,
                "Painel (voz)",
                missing="Nenhum worker conectado para a voz. Ligue o Worker no PC.",
            )
        except WorkerUnavailable as e:
            raise LLMUnavailable(str(e)) from e

    async def transcribe(self, audio: bytes, mime: str, language: str) -> str:
        payload = {"audio_b64": base64.b64encode(audio).decode(), "mime": mime, "idioma": language}
        r = await self._task("transcrever", payload)
        return str(r["texto"])

    async def speak(self, text: str, span: int | None = None) -> bytes:
        payload: dict[str, Any] = {"texto": text}
        if span is not None:
            payload["trecho"] = span
        r = await self._task("falar", payload)
        return base64.b64decode(str(r["audio_b64"]))


class Pc:
    """PC commands (worker task `pc`): open site/program, search, shut down; turning on goes
    through Wake-on-LAN, since with the PC off there is no worker."""

    def __init__(self, host: Host) -> None:
        self.host = host

    async def run(self, request: dict[str, Any]) -> dict[str, Any]:
        if request.get("acao") == "ligar":
            await asyncio.to_thread(wake_pc, self.host.settings)
            return {"detalhe": "Sinal de ligar enviado; o PC deve ligar em instantes."}
        return await self.host.worker_task(
            "pc",
            request,
            30,
            "Painel (PC)",
            missing="Nenhum worker conectado: o PC está desligado ou o Worker parado.",
        )


def wake_pc(settings: Any) -> None:
    """Wake-on-LAN over the internet: magic packet (6×FF + MAC 16×) over UDP to the home DDNS."""
    destination = settings.wol_destino
    if not destination:
        file = Path(settings.wol_ip_arquivo).expanduser()
        destination = file.read_text().strip() if file.is_file() else ""
    if not destination:
        raise RuntimeError("IP de casa desconhecido: ligue o PC uma vez para o worker registrá-lo.")
    package = b"\xff" * 6 + bytes.fromhex(settings.wol_mac.replace(":", "")) * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(package, (destination, settings.wol_porta))


def background(host: Host) -> Iterator[Coroutine[Any, Any, None]]:
    settings = host.settings
    if not settings.painel_ntfy_url:
        return
    notifier = Notifier(
        host.state.nagger,
        Tasks(host).list_all,
        settings.painel_ntfy_url,
        settings.painel_ntfy_token.get_secret_value(),
        extras=Alerts(host).all,
    )
    yield notifier.rodar(60 * settings.painel_cobranca_minutos)


PLUGIN = Plugin(
    id="solumia.painel",
    name="Painel",
    setup=setup,
    routes=(Route(router, "/api/painel"),),
    background=background,
    ready=ready,
)
