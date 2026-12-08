"""Exams (Concursos) as a platform plugin: `/api/concursos` and the jobs map at `/api/vagas`."""

from collections.abc import Coroutine, Iterator
from functools import partial
from typing import Any

from exams.api import IA, router
from exams.api_jobs import router as jobs_router
from exams.exams import Exams
from exams.jobs import Slots
from exams.radar import Radar
from exams.rumors import Rumors
from shared.plugins import Host, Plugin, Route


def setup(host: Host) -> None:
    settings = host.settings
    state = host.state
    state.concursos = Exams(settings.concursos_dir)
    # study plan through Claude Code (PC subscription); never the Anthropic API
    state.concursos_ia = IA(host.claude_json("Concursos (plano)"), host.claude_available)
    state.vagas = Slots(settings.concursos_dir)
    # local LLM without reasoning extracts radar data and classifies materials
    state.concursos_llm = host.chat("Concursos", 600, think=False)
    state.concursos_busca = partial(search, state.internet)
    state.concursos_radar = Radar(
        settings.concursos_dir,
        state.concursos_llm,
        (settings.concursos_origem_cidade, settings.concursos_origem_uf),
    )
    state.concursos_rumores = Rumors(settings.concursos_dir)
    # the jobs map uses the municipalities (IBGE) already downloaded by the radar
    state.vagas.geo = state.concursos_radar.geo
    host.provide("alerts", partial(alerts, state))


async def search(internet: Any, query: str) -> dict[str, Any]:
    return await internet.use("buscar_web", {"consulta": query})


def alerts(state: Any) -> list[dict[str, Any]]:
    """Exam dates and followed rumors, for the Panel reminders."""
    return state.concursos.alerts() + state.concursos_rumores.alerts()


def background(host: Host) -> Iterator[Coroutine[Any, Any, None]]:
    hours = host.settings.concursos_radar_horas
    if hours <= 0:
        return
    yield host.state.concursos_radar.rodar(3600 * hours)
    # followed rumors: Claude looks for news once a day
    yield host.state.concursos_rumores.rodar(host.state.concursos_ia.executar, 86400)


PLUGIN = Plugin(
    id="solumia.concursos",
    name="Concursos",
    setup=setup,
    routes=(Route(router, "/api/concursos"), Route(jobs_router, "/api/vagas")),
    background=background,
)
