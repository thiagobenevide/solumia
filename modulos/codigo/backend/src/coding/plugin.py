"""Code as a platform plugin: Claude Code tabs on the PC worker, at `/api/codigo`."""

import contextlib
from typing import Any

from coding.api import Executor, router
from coding.sessions import SessionNotFound, Sessions
from shared.plugins import Host, Plugin, Route

NO_WORKER = "Nenhum worker conectado. Ligue o Worker no PC (com o Claude Code logado)."


def setup(host: Host) -> None:
    sessions = Sessions(host.settings.codigo_dir)
    host.state.sessoes_codigo = sessions
    # the steps come back through the `codigo` channel and go into the tab
    host.on_worker_event("codigo", Steps(sessions).add)
    worker = CodeTasks(host)
    host.state.executor_codigo = Executor(worker.ask, worker.available)


class Steps:
    def __init__(self, sessions: Sessions) -> None:
        self.sessions = sessions

    def add(self, dados: dict[str, Any]) -> None:
        dados = dict(dados)
        # Tab deleted while Claude was finishing: the step is discarded.
        with contextlib.suppress(SessionNotFound):
            self.sessions.adicionar(str(dados.pop("sessao_id", "")), dados)


class CodeTasks:
    """`codigo.*` tasks on the PC worker (Claude Code logged in there, inside the repository)."""

    def __init__(self, host: Host) -> None:
        self.host = host

    def available(self) -> str | None:
        return None if self.host.worker_connected() else NO_WORKER

    async def ask(self, task: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.host.worker_task(task, payload, 60, "Código", missing=NO_WORKER)


PLUGIN = Plugin(
    id="solumia.codigo",
    name="Código",
    setup=setup,
    # PC commands: besides the token, a recent Authenticator code.
    routes=(Route(router, "/api/codigo", totp=True),),
)
