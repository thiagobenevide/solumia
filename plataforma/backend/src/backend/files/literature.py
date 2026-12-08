"""Literature shelf: the readable files of Arquivos (PDF and documents) joined with the
Leituras cards that have no file, each one classified as `artigo` (scientific article),
`livro` or `outro`.

Claude (Claude Code, `executar_json` on the worker) classifies in batches what is not classified yet
(`POST /classificar`, `todos: true` redoes everything). Files keep it in `meta.json` (`material`,
`subtipo`, `autores`, `ano`, `area`); cards without a file keep it in their own fields (`tipo`,
`tipo_publicacao`, `autor`, `ano`, `area`).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.api.deps import require_client_api_key
from backend.files.library import Collection
from backend.files.mapping import pages_pdf
from backend.files.rewrite import Rewrite

logger = logging.getLogger("gateway.literatura")

MATERIALS = ["artigo", "livro", "outro"]
READABLE_TYPES = ("pdf", "documento")
BATCH = 20
LIMIT_START = 1500  # characters of the first pages: Claude recognizes the work and summarizes it
MODEL = "sonnet"

SYSTEM = (
    "You are a librarian. For each item (a file or a reading card), decide what it is: "
    "\"artigo\" = scientific article (journal or conference paper, preprint, thesis chapter "
    "published as a paper, systematic review); \"livro\" = book or book chapter; \"outro\" = "
    "anything else (slides, handout, report, standard, documentation, thesis or dissertation,"
    " spreadsheet, personal document). Use the title, the file name and the start of the "
    "text. Answer in Brazilian Portuguese for the free fields: `subtipo` (short: \"artigo de "
    "periódico\", \"anais de congresso\", \"preprint\", \"livro técnico\", \"capítulo\", \"tese\", "
    "\"dissertação\", \"slides\", \"relatório\", \"norma\", \"apostila\", "
    "\"documentação\"…), `autores` "
    "(\"Sobrenome, N.; Sobrenome, N.\" or \"\" if unknown), `ano` (integer or null) and `area` "
    "(one short area such as \"Engenharia de software\", \"Finanças\", \"Saúde\"). `resumo`: 2 to 3"
    " sentences in Brazilian Portuguese saying what the work covers, from the text you see "
    "(\"\" if there is no text). Never invent authors or years that are not in the text; leave "
    "them empty."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "itens": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "material": {"type": "string", "enum": MATERIALS},
                    "subtipo": {"type": "string"},
                    "autores": {"type": "string"},
                    "ano": {"type": ["integer", "null"]},
                    "area": {"type": "string"},
                    "resumo": {"type": "string"},
                },
                "required": ["id", "material", "subtipo", "autores", "ano", "area", "resumo"],
            },
        }
    },
    "required": ["itens"],
}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _material_of_card(tipo: str) -> str | None:
    """A card's `tipo` as a shelf material (old cards say "livro" by default, so it counts as
    unclassified only when it has no `tipo_publicacao`)."""
    if tipo in MATERIALS:
        return tipo
    return None


def item_of_file(meta: dict[str, Any], card: dict[str, Any] | None) -> dict[str, Any]:
    card = card or {}
    return {
        "id": meta["id"],
        "origem": "arquivo",
        "arquivo_id": meta["id"],
        "leitura_id": card.get("id"),
        "titulo": meta["titulo"],
        "material": meta.get("material"),
        "subtipo": meta.get("subtipo") or "",
        "autores": meta.get("autores") or card.get("autor") or "",
        "ano": meta.get("ano") or card.get("ano"),
        "area": meta.get("area") or card.get("area") or "",
        "resumo": meta.get("resumo") or "",
        "notas": meta.get("notas") or "",
        "status_leitura": card.get("status"),
        "destaques": meta.get("destaques", 0),
        "pasta": meta.get("pasta", ""),
        "tipo": meta["tipo"],
        "status": meta["status"],
    }


def item_of_card(card: dict[str, Any]) -> dict[str, Any]:
    classified = bool(card.get("tipo_publicacao"))
    return {
        "id": f"leitura:{card['id']}",
        "origem": "leitura",
        "arquivo_id": None,
        "leitura_id": card["id"],
        "titulo": card.get("titulo") or "",
        "material": _material_of_card(card.get("tipo") or "") if classified else None,
        "subtipo": card.get("tipo_publicacao") or "",
        "autores": card.get("autor") or "",
        "ano": card.get("ano"),
        "area": card.get("area") or "",
        "resumo": "",
        "notas": "",
        "status_leitura": card.get("status"),
        "destaques": 0,
        "pasta": "",
        "tipo": "leitura",
        "status": "pronto",
    }


class Shelf:
    def __init__(self, app: Any) -> None:
        self.app = app
        self.state: dict[str, Any] = {"estado": "parado"}
        self.running: asyncio.Task[None] | None = None

    @property
    def collection(self) -> Collection:
        b: Collection = self.app.state.collection
        return b

    @property
    def studies(self) -> Any:
        return getattr(self.app.state, "studies", None)

    @property
    def claude(self) -> Rewrite:
        r: Rewrite = self.app.state.reescrita
        return r

    def _cards(self) -> list[dict[str, Any]]:
        if self.studies is None:
            return []
        cards: list[dict[str, Any]] = self.studies.readings.ler()
        return cards

    def items(self) -> list[dict[str, Any]]:
        cards = self._cards()
        by_file = {}
        for c in cards:
            if c.get("arquivo_id"):
                by_file[c["arquivo_id"]] = c
        items = []
        for meta in self.collection.list_all():
            if meta.get("tipo") in READABLE_TYPES:
                items.append(item_of_file(meta, by_file.get(meta["id"])))
        files = {m["id"] for m in self.collection.list_all()}
        for c in cards:
            if not c.get("arquivo_id") or c["arquivo_id"] not in files:
                items.append(item_of_card(c))
        return items

    # --- classification ---

    def start(self, todos: bool) -> dict[str, Any]:
        if self.running is not None and not self.running.done():
            raise HTTPException(409, "A organização já está rodando.")
        reason = self.claude.disponivel()
        if reason or self.claude.executar_json is None:
            raise HTTPException(503, reason or "Claude indisponível neste servidor.")
        pending = []
        for item in self.items():
            if todos or not item["material"]:
                pending.append(item)
        self.state = {"estado": "rodando", "feitos": 0, "total": len(pending), "erro": None,
                      "iniciado": _now()}
        self.running = asyncio.create_task(self._run(pending))
        return self.state

    def _describe(self, item: dict[str, Any]) -> dict[str, Any]:
        if item["origem"] == "leitura":
            return {"id": item["id"], "titulo": item["titulo"], "autor": item["autores"],
                    "ano": item["ano"], "inicio": ""}
        meta = self.collection.obter(item["arquivo_id"])
        start = ""
        pdf = self.collection.path_pdf(item["arquivo_id"])
        pages: list[str] = []
        if pdf is not None:
            pages = pages_pdf(pdf)
            start = re.sub(r"\s+", " ", " ".join(pages[:2]))[:LIMIT_START]
        return {"id": item["id"], "titulo": meta["titulo"], "nome": meta["nome_original"],
                "paginas": len(pages), "inicio": start}

    async def _run(self, pending: list[dict[str, Any]]) -> None:
        try:
            for i in range(0, len(pending), BATCH):
                batch = pending[i:i + BATCH]
                described = []
                for item in batch:
                    described.append(await asyncio.to_thread(self._describe, item))
                answer = await self._ask(described)
                by_id = {}
                for it in batch:
                    by_id[it["id"]] = it
                for r in answer.get("itens") or []:
                    item = by_id.get(r.get("id"))
                    if item is not None and r.get("material") in MATERIALS:
                        self._save(item, r)
                self.state["feitos"] = min(len(pending), i + len(batch))
            self.state.update(estado="concluido", concluido=_now())
        except Exception as e:  # noqa: BLE001 — the state shows the error in the app
            logger.exception("literatura: classificação falhou")
            self.state.update(estado="erro", erro=str(e) or type(e).__name__, concluido=_now())

    async def _ask(self, described: list[dict[str, Any]]) -> dict[str, Any]:
        assert self.claude.executar_json is not None
        prompt = "Classify these items:\n" + json.dumps(described, ensure_ascii=False)
        return await self.claude.executar_json({
            "prompt": prompt, "sistema": SYSTEM, "esquema": SCHEMA,
            "effort": "medium", "limite_s": 280, "modelo": MODEL, "ferramentas": "",
        })

    def _save(self, item: dict[str, Any], r: dict[str, Any]) -> None:
        if item["origem"] == "arquivo":
            self.collection.edit(item["arquivo_id"], {
                "material": r["material"], "subtipo": r["subtipo"], "autores": r["autores"],
                "ano": r["ano"], "area": r["area"], "resumo": r.get("resumo") or "",
            })
            return
        fields = {"tipo": r["material"], "tipo_publicacao": r["subtipo"] or r["material"]}
        if r["autores"] and not item["autores"]:
            fields["autor"] = r["autores"]
        if r["ano"] and not item["ano"]:
            fields["ano"] = r["ano"]
        if r["area"] and not item["area"]:
            fields["area"] = r["area"]
        self.studies.edit_reading(item["leitura_id"], fields)


# --- routes ---

router = APIRouter(
    prefix="/api/arquivos/literatura",
    tags=["arquivos"],
    dependencies=[Depends(require_client_api_key)],
)


def get_shelf(request: Request) -> Shelf:
    s: Shelf | None = getattr(request.app.state, "estante", None)
    if s is None:
        s = request.app.state.estante = Shelf(request.app)
    return s


ShelfDep = Annotated[Shelf, Depends(get_shelf)]


class RequestClassify(BaseModel):
    todos: bool = False


@router.get("")
def list_items(s: ShelfDep) -> Any:
    return {"itens": s.items(), "organizacao": s.state}


@router.get("/classificar")
def classify_state(s: ShelfDep) -> Any:
    return s.state


@router.post("/classificar", status_code=202)
async def classify(s: ShelfDep, pedido: RequestClassify | None = None) -> Any:
    return s.start(bool(pedido and pedido.todos))
