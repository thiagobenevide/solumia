"""Studies as a platform plugin, at `/api/estudos`."""

from datetime import date
from typing import Any

from shared.plugins import Chat, Host, LLMUnavailable, Plugin, Route
from studies.api import router
from studies.language import Language
from studies.studies import AREAS, Studies

VOICE_MISSING = "Nenhum worker conectado para a voz. Ligue o Worker no PC."


def setup(host: Host) -> None:
    settings = host.settings
    state = host.state
    studies = Studies(settings.estudos_dir, marcacoes=state.collection.markings_of_project)
    state.studies = studies
    # reading records created by the Files mapping start in the first area
    state.estudos_area_padrao = AREAS[0]
    # Language: local LLM without reasoning (answers in seconds) and the worker voice
    # (`falar_marcado`, `avaliar_leitura`). Never Claude.
    chat = RuntimeChat(host.chat("Estudos (idiomas)", 600, think=False))
    state.linguagem = Language(
        settings.estudos_dir,
        chat=chat.send,
        worker=VoiceTasks(host).run,
        texto_do_arquivo=host.document_text,
        somar_minutos=studies.add_up_minutes,
    )
    actions = Actions(studies)
    host.provide("period_data", actions.reading_now)
    host.provide(
        "actions",
        {
            "criar_projeto_estudo": (
                '{"tipo": "criar_projeto_estudo", "nome": "...", "descricao": "...", '
                '"secoes": ["..."]}',
                actions.project,
            ),
            "criar_leitura": (
                '{"tipo": "criar_leitura", "titulo": "...", "autor": "...", "area": "Economia", '
                '"tipo_texto": "livro|artigo"}',
                actions.reading,
            ),
        },
    )


class RuntimeChat:
    def __init__(self, chat: Chat) -> None:
        self.chat = chat

    async def send(self, messages: list[dict[str, str]]) -> str:
        try:
            return await self.chat(messages)
        except LLMUnavailable as e:
            raise RuntimeError(str(e)) from e


class VoiceTasks:
    def __init__(self, host: Host) -> None:
        self.host = host

    async def run(self, name: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.host.worker_task(
            name, payload, 300, "Estudos (voz)", missing=VOICE_MISSING
        )


class Actions:
    """What the Panel chat can create in Studies, and what Health crosses with the period."""

    def __init__(self, studies: Studies) -> None:
        self.studies = studies

    def reading_now(self, start: date, end: date) -> list[str]:
        reading = self.studies.list_readings(status="lendo")
        if not reading:
            return []
        lines = ["## Estudos: lendo agora"]
        for x in reading[:10]:
            lines.append(f"- {x['titulo']}")
        return lines

    async def project(self, a: dict[str, Any], _llm: Any) -> str:
        sections: list[str] = []
        for x in (a.get("secoes") or [])[:30]:
            sections.append(str(x)[:200])
        p = self.studies.create_project(
            {
                "nome": str(a.get("nome") or a.get("titulo") or "Projeto")[:200],
                "descricao": str(a.get("descricao") or "")[:4000],
                "secoes": sections,
            }
        )
        return f"Projeto de estudo criado: {p['nome']}"

    async def reading(self, a: dict[str, Any], _llm: Any) -> str:
        kind = "livro"
        if a.get("tipo_texto") in ("livro", "artigo"):
            kind = a["tipo_texto"]
        data = {
            "titulo": str(a["titulo"])[:300],
            "autor": str(a.get("autor") or "")[:200],
            "area": str(a.get("area") or "Geral")[:60],
            # `tipo` is the action's; the text's comes in `tipo_texto`
            "tipo": kind,
        }
        x = self.studies.create_reading(data)
        return f"Leitura adicionada em Estudos: {x['titulo']}"


PLUGIN = Plugin(
    id="solumia.estudos",
    name="Estudos",
    setup=setup,
    routes=(Route(router, "/api/estudos"),),
)
