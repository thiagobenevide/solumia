"""Routines as a platform plugin: Kanban board at `/api/rotinas`."""

from datetime import date

from routines.api import router
from routines.board import Frame
from shared.plugins import Host, Plugin, Route


def setup(host: Host) -> None:
    frame = Frame(host.settings.rotinas_dir)
    host.state.quadro = frame
    host.state.rotinas_llm = host.chat("Rotinas")
    host.provide("tasks", frame)
    host.provide("period_data", PeriodData(frame).lines)


class PeriodData:
    """Board right now, for the health analysis."""

    def __init__(self, frame: Frame) -> None:
        self.frame = frame

    def lines(self, start: date, end: date) -> list[str]:
        return ["## Rotinas (quadro de tarefas agora)", self.frame.contexto()[:2500]]


PLUGIN = Plugin(
    id="solumia.rotinas",
    name="Rotinas",
    setup=setup,
    routes=(Route(router, "/api/rotinas"),),
)
