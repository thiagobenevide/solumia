"""Design as a platform plugin: boards, wireframes and notebooks at `/api/design`."""

from typing import Any
from uuid import uuid4

from design import flows
from design.ai_wireframe import KINDS
from design.api import router
from design.boards import Frames
from design.images import Images
from design.notebooks import router as notebooks_router
from shared.plugins import Host, Plugin, Route


def setup(host: Host) -> None:
    settings = host.settings
    state = host.state
    state.quadros_design = Frames(settings.design_dir)
    state.wireframes_design = Frames(settings.design_dir, "wireframes", KINDS)
    state.cadernos_design = Frames(settings.design_dir, "cadernos")
    state.imagens_design = Images(
        settings.design_dir, settings.google_busca_chave, settings.google_busca_cx
    )
    # A flow from large code can take minutes on the local LLM (the answer goes through a task).
    state.design_llms = {"local": host.chat("Design", timeout=600)}
    actions = Actions(state.quadros_design, state.cadernos_design)
    host.provide(
        "actions",
        {
            "criar_caderno": ('{"tipo": "criar_caderno", "titulo": "..."}', actions.notebook),
            "criar_quadro": ('{"tipo": "criar_quadro", "titulo": "..."}', actions.board),
            "criar_fluxograma": (
                '{"tipo": "criar_fluxograma", "titulo": "...", "descricao": "etapas e decisões"}',
                actions.flowchart,
            ),
        },
    )


class Actions:
    """What the Panel chat can create in Design."""

    def __init__(self, boards: Frames, notebooks: Frames) -> None:
        self.boards = boards
        self.notebooks = notebooks

    async def notebook(self, a: dict[str, Any], _llm: Any) -> str:
        c = self.notebooks.criar({"titulo": str(a.get("titulo") or "Caderno")[:200]})
        return f"Caderno criado no Design: {c['titulo']}"

    async def board(self, a: dict[str, Any], _llm: Any) -> str:
        q = self.boards.criar({"titulo": str(a.get("titulo") or "Quadro")[:200]})
        return f"Quadro criado no Design: {q['titulo']}"

    async def flowchart(self, a: dict[str, Any], llm: Any) -> str:
        request = str(a.get("descricao") or a.get("titulo") or "")
        flow = await flows.generate(llm, request)
        title = str(a.get("titulo") or flow.get("titulo") or "Fluxograma")[:200]
        q = self.boards.criar({"titulo": title, "elementos": flows.elements(flow, uuid4().hex[:8])})
        return f"Fluxograma criado no Design: {q['titulo']} ({len(flow['nos'])} blocos)"


PLUGIN = Plugin(
    id="solumia.design",
    name="Design",
    setup=setup,
    routes=(Route(router, "/api/design"), Route(notebooks_router, "/api/design")),
)
