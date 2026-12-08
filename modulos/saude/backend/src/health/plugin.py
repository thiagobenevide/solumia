"""Health as a platform plugin, at `/api/saude`."""

import contextlib
from datetime import date
from typing import Any

from health.api import router
from health.coach import Ai
from health.workouts import Workouts
from shared.plugins import Chat, Host, Plugin, Route


def setup(host: Host) -> None:
    settings = host.settings
    state = host.state
    state.workouts = Workouts(settings.saude_dir, settings.saude_baixar_imagens)
    # health data is personal: the analyses use only the local LLM; the coach (workout and meals)
    # uses Claude Code by the user's choice
    state.saude_llm = host.chat("Saúde", timeout=600)
    state.saude_contexto = PeriodContext(host).text
    coach = Coach(host, state.saude_llm)
    state.saude_coach_ia = Ai(coach.run, coach.available)


class PeriodContext:
    """Data of the other plugins in the period (hook `period_data`), for the health analysis to
    cross with sleep and activity."""

    def __init__(self, host: Host) -> None:
        self.host = host

    def text(self, start: date, end: date) -> str:
        lines: list[str] = []
        for provider in self.host.collect("period_data"):
            with contextlib.suppress(Exception):
                lines += provider(start, end)
        return "\n".join(lines)


class Coach:
    """Week workout and meal photos: Claude Code (worker task `claude_json`; without a worker,
    this computer's `claude`), with the local LLM as an option. Never the Anthropic API."""

    def __init__(self, host: Host, local_chat: Chat) -> None:
        self.host = host
        self.local = host.json_local(local_chat)
        self.claude = host.claude_json("Saúde (treinador)")

    def available(self, provider: str) -> str | None:
        if self.host.worker_connected():
            return None
        if provider == "claude" and self.host.claude_available() is None:
            return None
        return "Nenhum worker conectado. Ligue o Worker no PC."

    async def run(self, request: dict[str, Any], provider: str) -> dict[str, Any]:
        if provider == "local":
            return await self.local(request)
        return await self.claude(request)


PLUGIN = Plugin(
    id="solumia.saude",
    name="Saúde",
    setup=setup,
    routes=(Route(router, "/api/saude"),),
)
