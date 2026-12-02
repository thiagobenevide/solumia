"""Impact map of a company: who and what moves its price (stocks, REITs, government measures,
external scenario, commodities), read by an LLM from the last headlines about the company. The
LLM only links facts; the code checks them: unknown tickers are dropped, each fact points to a
numbered headline (or is marked as general knowledge to be checked) and the map is kept for the
day, generated when the company is opened."""

import asyncio
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from finance import ai, fii_links
from finance.cvm import CVM, NICKNAMES, base_ticker

MAX_NODES = 18
MAX_HEADLINES = 30  # the local LLM answers in about a minute; 45 made it time out
KINDS = (
    "acao",
    "fii_tijolo",
    "fii_papel",
    "fii_hibrido",
    "governo",
    "externo",
    "commodity",
    "setor",
    "outro",
)
IMPACTS = ("positivo", "negativo", "misto", "neutro")
_DROPPED_WORDS = {"S.A.", "S.A", "SA", "S/A", "CIA", "CIA.", "COMPANHIA", "PARTICIPACOES", "-"}

SYSTEM = """You map what moves the share price of a Brazilian listed company, for an individual
investor analysing it. Use the numbered headlines given and well-known structural facts
(controlling shareholder, main clients and suppliers, tenants, regulators). Respond ONLY with JSON:
{"resumo": "...", "nos": [{"nome": "...", "ticker": "", "tipo": "acao", "relacao": "...",
"impacto": "negativo", "forca": 2, "fatos": [{"texto": "...", "noticia": 3}]}]}
Rules:
- Up to 18 nodes linked to the company: B3 stocks (clients, suppliers, controllers, competitors,
  partners), real estate funds (tipo fii_tijolo when it owns buildings leased to the company,
  fii_papel when it holds the company's credit/CRIs, fii_hibrido), government and state (tipo
  governo: taxes, MP, PL, regulation, state spending or cuts, interest rate), external scenario
  (tipo externo: China, USA, dollar, Fed), commodities (tipo commodity: oil, iron ore, pulp,
  grains) and the sector (tipo setor).
- ticker: the B3 code (e.g. PETR4, HGLG11) only when you are sure; otherwise "".
- relacao: one sentence on how the node is linked to the company.
- impacto: what the current facts mean for the company price: positivo, negativo, misto, neutro.
- forca: 1 weak, 2 medium, 3 strong influence.
- fatos: short facts. "noticia" is the headline number the fact comes from; 0 only for a
  well-known structural fact (it will be shown as "conhecimento geral, conferir").
- Never invent laws, numbers or tickers. Government measures only when they are in a headline.
- resumo: 2 to 3 sentences on where the company depends on others right now.
Write in Brazilian Portuguese."""


def search_name(company: dict[str, Any]) -> str:
    """How the news calls the company: the popular nickname (Banco do Brasil, Petrobras) or the
    registered name without S.A./Cia."""
    best = ""
    for nickname, ticker in NICKNAMES.items():
        if ticker in company["tickers"] and len(nickname) > len(best):
            best = nickname
    if len(best) > 3:
        return best.title()
    words = []
    for w in company["nome"].replace("BCO ", "BANCO ").split():
        if w.upper() not in _DROPPED_WORDS:
            words.append(w)
    return " ".join(words[:3]).title()


def news_queries(name: str, ticker: str) -> list[tuple[str, int]]:
    """(query, days): the company itself and what the government or the world does to it."""
    return [
        (f'"{name}" OR {ticker}', 30),
        (
            f'"{name}" (governo OR imposto OR "medida provisória" OR "projeto de lei" OR '
            "regulação OR estatal OR China OR dólar)",
            60,
        ),
    ]


def merge_headlines(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    headlines: list[dict[str, Any]] = []
    seen: set[str] = set()
    for r in results:
        for n in r.get("noticias") or []:
            key = n["titulo"].lower()
            if key in seen:
                continue
            seen.add(key)
            headlines.append(n)
    headlines.sort(key=lambda n: n.get("data") or "", reverse=True)
    return headlines[:MAX_HEADLINES]


def prompt(
    company: dict[str, Any], ticker: str, peers: list[dict[str, Any]], headlines: list[Any]
) -> str:
    lines = [
        f"Company: {company['nome']} ({ticker}), sector {company['setor']}.",
        f"Activity: {company.get('atividade') or '-'}",
        "Same-sector companies on B3: "
        + "; ".join(f"{p['nome']} ({', '.join(p['tickers'])})" for p in peers[:20]),
        "",
        "Headlines (number, date, source, title):",
    ]
    for i, n in enumerate(headlines, 1):
        lines.append(f"[{i}] {(n.get('data') or '')[:10]} {n.get('fonte') or ''}: {n['titulo']}")
    return "\n".join(lines)


async def generate(
    llm: ai.ChatLLM,
    cvm: CVM,
    company: dict[str, Any],
    ticker: str,
    headlines: list[dict[str, Any]],
    reviewer: ai.ChatLLM | None = None,
) -> dict[str, Any]:
    """The local LLM does the work; Claude (`reviewer`) is only called when the local answer fails
    or is clearly wrong (`quality_problem`), and its map is kept only if it is better."""
    peers = []
    for x in cvm.indice():
        if x["tipo"] == "acao" and x["setor"] == company["setor"] and x["cnpj"] != company["cnpj"]:
            peers.append(x)
    text = prompt(company, ticker, peers, headlines)
    known = known_tickers(cvm)
    result = await _attempt(llm, text, ticker, known, headlines)
    result["gerado_por"] = "local"
    if result["problema"] and reviewer is not None:
        second = await _attempt(reviewer, text, ticker, known, headlines)
        if not second["problema"] or len(second["nos"]) > len(result["nos"]):
            second["gerado_por"] = "claude"
            second["motivo_revisao"] = result["problema"]
            result = second
    links = await asyncio.to_thread(fii_links.find, cvm, company, search_name(company))
    result["nos"] = fii_links.merge(result["nos"], links)
    return {
        "ticker": ticker,
        "nome": company["nome"],
        "setor": company["setor"],
        "data": date.today().isoformat(),
        "noticias": headlines,
        **result,
    }


async def _attempt(
    llm: ai.ChatLLM, text: str, ticker: str, known: set[str], headlines: list[dict[str, Any]]
) -> dict[str, Any]:
    try:
        data = await ai._ask_json(llm, SYSTEM, text)
    except Exception as e:  # noqa: BLE001 — LLM off, timeout or no JSON: the reviewer may fix it
        return {"resumo": "", "nos": [], "problema": f"a IA falhou ({str(e) or type(e).__name__})"}
    nodes = clean_nodes(data, ticker, known, headlines)
    resumo = str(data.get("resumo") or "") if isinstance(data, dict) else ""
    problem = quality_problem(data, nodes, known, headlines)
    return {"resumo": resumo, "nos": nodes, "problema": problem}


def quality_problem(
    data: Any, nodes: list[dict[str, Any]], known: set[str], headlines: list[dict[str, Any]]
) -> str:
    """Why the answer is not good enough (empty when it is): too few links, made-up tickers or
    facts that do not come from the headlines."""
    if len(nodes) < 3:
        return "poucas ligações"
    raw = data.get("nos") if isinstance(data, dict) else []
    given = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, dict) and item.get("ticker"):
            given.append(base_ticker(str(item["ticker"])))
    invented = [t for t in given if t not in known]
    if len(invented) >= 2 and len(invented) * 2 > len(given):
        return "tickers inexistentes: " + ", ".join(invented[:5])
    facts = [f for n in nodes for f in n["fatos"]]
    sourced = [f for f in facts if not f["conferir"]]
    if headlines and facts and len(sourced) * 10 < len(facts) * 3:
        return "fatos sem notícia de origem"
    return ""


def known_tickers(cvm: CVM) -> set[str]:
    tickers: set[str] = set()
    for x in cvm.indice():
        tickers.update(x["tickers"])
    return tickers


def clean_nodes(
    data: Any, focus: str, known: set[str], headlines: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """What the LLM said, checked: kinds and impacts from the allowed lists, tickers that exist
    on B3 (others become plain names), each fact tied to its headline, no duplicates."""
    raw = data.get("nos") if isinstance(data, dict) else None
    nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict) or not str(item.get("nome") or "").strip():
            continue
        ticker = base_ticker(str(item.get("ticker") or ""))
        if ticker not in known or ticker == focus:
            ticker = ""
        name = str(item["nome"]).strip()
        key = ticker or name.lower()
        if key in seen:
            continue
        seen.add(key)
        facts = clean_facts(item.get("fatos"), headlines)
        if not facts and not str(item.get("relacao") or "").strip():
            continue
        nodes.append(
            {
                "id": f"n{len(nodes) + 1}",
                "nome": name,
                "ticker": ticker,
                "tipo": _choice(item.get("tipo"), KINDS, "outro"),
                "relacao": str(item.get("relacao") or "").strip(),
                "impacto": _choice(item.get("impacto"), IMPACTS, "neutro"),
                "forca": _strength(item.get("forca")),
                "fatos": facts,
            }
        )
        if len(nodes) >= MAX_NODES:
            break
    return nodes


def clean_facts(raw: Any, headlines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    facts = []
    for f in raw if isinstance(raw, list) else []:
        if not isinstance(f, dict) or not str(f.get("texto") or "").strip():
            continue
        fact: dict[str, Any] = {"texto": str(f["texto"]).strip(), "conferir": True}
        number = f.get("noticia")
        if isinstance(number, int) and 1 <= number <= len(headlines):
            n = headlines[number - 1]
            fact.update(conferir=False, titulo=n["titulo"], url=n["url"], fonte=n.get("fonte"))
            fact["data"] = n.get("data")
        facts.append(fact)
    return facts[:5]


def _choice(value: Any, allowed: tuple[str, ...], default: str) -> str:
    v = str(value or "").strip().lower()
    return v if v in allowed else default


def _strength(value: Any) -> int:
    try:
        return min(max(int(value), 1), 3)
    except (TypeError, ValueError):
        return 1


# ---------- day cache ----------


def cache_path(cvm: CVM, ticker: str) -> Path:
    folder = cvm.pasta.parent / "mapas_impacto"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{re.sub(r'[^A-Z0-9]', '', ticker.upper())}.json"


def load(cvm: CVM, ticker: str) -> dict[str, Any] | None:
    path = cache_path(cvm, ticker)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(cvm: CVM, impact_map: dict[str, Any]) -> None:
    path = cache_path(cvm, impact_map["ticker"])
    path.write_text(json.dumps(impact_map, ensure_ascii=False), encoding="utf-8")


def is_today(impact_map: dict[str, Any] | None) -> bool:
    return bool(impact_map) and impact_map.get("data") == date.today().isoformat()
