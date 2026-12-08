"""Worker side (optional): tasks the backend sends with Host.worker_task("example.task", ...)."""

from typing import Any

from shared.plugins import WorkerContext, WorkerHandler, WorkerPlugin


async def run(task: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"eco": payload}


def build(_context: WorkerContext) -> WorkerHandler:
    return run


WORKER_PLUGIN = WorkerPlugin(id="solumia.example", tasks=frozenset({"example.task"}), build=build)
