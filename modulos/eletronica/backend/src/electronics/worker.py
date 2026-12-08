"""Worker side of Electronics: SPICE simulation (`simular_spice`) with this PC's ngspice."""

from typing import Any

from shared.ngspice import run_ngspice
from shared.plugins import WorkerContext, WorkerHandler, WorkerPlugin


async def simulate(_task: str, payload: dict[str, Any]) -> dict[str, Any]:
    return await run_ngspice(str(payload["netlist"]), float(payload.get("timeout_s", 120)))


def build(_context: WorkerContext) -> WorkerHandler:
    return simulate


WORKER_PLUGIN = WorkerPlugin(
    id="solumia.eletronica", tasks=frozenset({"simular_spice"}), build=build
)
