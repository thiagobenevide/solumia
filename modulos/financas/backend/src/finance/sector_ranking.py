"""Opportunity ranking by sector: every listed company (CVM) with its yearly statements, today's
B3 quote and the same objective rules as the portfolio second opinion (indicator checks and the
Graham/Bazin fair price). The statements are read once a day (slow: whole DFP files); the quotes
come in a single call and refresh during the day."""

import json
import threading
from datetime import date
from statistics import median
from typing import Any

from finance import analysis
from finance.cvm import CVM

TOP = 10
OTHERS = 30  # competitors shown after the top 10 for the comparison
MIN_DAILY_VOLUME = 1_000_000.0  # R$ traded per day: below this the quote is not a real price
QUALITY_WEIGHT = 0.6  # the rest of the score is the discount to the fair price
COMPARED = (
    "roe",
    "margem_liquida",
    "margem_ebitda",
    "divida_liquida_ebitda",
    "liquidez_corrente",
    "cresc_receita",
    "cresc_lucro",
    "pl",
    "pvp",
    "dy",
    "desconto_pct",
)
_FILE = "fundamentos_setores.json"
_BUILDING = threading.Lock()


def load(cvm: CVM) -> tuple[list[dict[str, Any]] | None, bool]:
    """Companies with statements from the day file and whether it is from today."""
    path = cvm.pasta / _FILE
    if not path.exists():
        return None, False
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, False
    return stored["empresas"], stored["data"] == date.today().isoformat()


def start_build(cvm: CVM) -> bool:
    """Rebuilds the day file in a background thread; False when a build is already running."""
    if not _BUILDING.acquire(blocking=False):
        return False
    threading.Thread(target=_build_and_release, args=(cvm,), daemon=True).start()
    return True


def building() -> bool:
    return _BUILDING.locked()


def _build_and_release(cvm: CVM) -> None:
    try:
        build(cvm)
    finally:
        _BUILDING.release()


def build(cvm: CVM) -> list[dict[str, Any]]:
    statements = cvm.all_statements(3)
    trailing = cvm.all_trailing(statements)
    companies = []
    for x in cvm.indice():
        if x["tipo"] != "acao":
            continue
        years = statements.get(x["codigo_cvm"]) or []
        if not years:
            continue
        companies.append(
            {
                "nome": x["nome"],
                "codigo_cvm": x["codigo_cvm"],
                "setor": x["setor"] or "Sem setor",
                "atividade": x["atividade"],
                "tickers": x["tickers"],
                "demonstrativos": years,
                "ultimos_12m": trailing.get(x["codigo_cvm"]),
            }
        )
    path = cvm.pasta / _FILE
    payload = {"data": date.today().isoformat(), "empresas": companies}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return companies


def rank(
    companies: list[dict[str, Any]], quotes: dict[str, Any], owned: set[str] | None = None
) -> dict[str, Any]:
    """Sectors, best opportunity first: the top 10 liquid companies of each, the next competitors
    and the sector median of each compared indicator."""
    owned = owned or set()
    by_sector: dict[str, list[dict[str, Any]]] = {}
    for c in companies:
        row = company_row(c, quotes)
        if row is None:
            continue
        row["na_carteira"] = row["ticker"] in owned
        by_sector.setdefault(c["setor"], []).append(row)
    sectors = []
    for name, rows in by_sector.items():
        rows.sort(key=lambda r: -r["score"])
        sectors.append(
            {
                "setor": name,
                "total": len(rows),
                "mediana": sector_median(rows),
                "empresas": rows[:TOP],
                "concorrentes": rows[TOP : TOP + OTHERS],
                "melhor_score": rows[0]["score"],
            }
        )
    sectors.sort(key=lambda s: -s["melhor_score"])
    return {"setores": sectors, "regras": RULES}


RULES = (
    "Score = 60% nota dos indicadores da CVM (ROE, margens, dívida, liquidez, lucro e receita "
    "consistentes, P/L, P/VP, dividend yield) + 40% desconto da cotação ao preço justo médio de "
    "Graham e Bazin. Só entram ações com mais de R$ 1 milhão negociado no dia. Balanços anuais "
    "(DFP) da CVM; cotação da B3 com atraso de alguns minutos. É uma leitura dos números, não "
    "uma recomendação de investimento: a decisão é sua."
)


def company_row(c: dict[str, Any], quotes: dict[str, Any]) -> dict[str, Any] | None:
    ticker, quote = liquid_ticker(c["tickers"], quotes)
    if quote is None:
        return None
    dem = analysis.clean_statements(c["demonstrativos"])
    if not dem:
        return None
    preco = float(quote["preco"])
    base = {"acoes": 0, "setor": c["setor"]}
    serie = []
    for i, d in enumerate(dem):
        serie.append(analysis.indicators_year(d, dem[i - 1] if i else None, base))
    ult, ind, recent = analysis.current_basis(dem, serie, c.get("ultimos_12m"), base)
    val = analysis.valuation({"cotacao": preco, "acoes": 0, "preco_teto": 0}, ult, ind)
    checks = analysis.run_checks(serie, val)
    note = analysis.checks_note(checks)
    price_level, _ = analysis.fair_price_reason(preco, val)
    fair = fair_price(val)
    discount = (fair / preco - 1) * 100 if fair else None
    last = serie[-1]
    return {
        "ticker": ticker,
        "tickers": c["tickers"],
        "nome": c["nome"],
        "codigo_cvm": c["codigo_cvm"],
        "atividade": c["atividade"],
        "ano": last["ano"],
        "financeira": last["financeira"],
        "preco": preco,
        "variacao_pct": quote.get("variacao_pct"),
        "volume_financeiro": round(financial_volume(quote), 2),
        "valor_mercado": quote.get("valor_mercado"),
        "periodo": recent["periodo"] if recent else None,
        "receita": ult.get("receita_liquida"),
        "lucro": ult.get("lucro_liquido"),
        "nota": note,
        "score": opportunity_score(note, discount),
        "opiniao": analysis.opinion(note, price_level),
        "preco_justo": round(fair, 2) if fair else None,
        "desconto_pct": round(discount, 1) if discount is not None else None,
        "reprovado_em": [ch["nome"] for ch in checks if ch["ok"] is False],
        **{k: _round(last.get(k)) for k in COMPARED if k in last},
        "pl": _round(val["pl"]),
        "pvp": _round(val["pvp"]),
        "dy": _round(val["dy"]),
    }


def liquid_ticker(tickers: list[str], quotes: dict[str, Any]) -> tuple[str, Any]:
    """The company's most traded class with enough volume (KLBN11 over KLBN3), or none."""
    best, best_quote, best_volume = "", None, 0.0
    for t in tickers:
        q = quotes.get(t)
        if not q or not q.get("preco"):
            continue
        volume = financial_volume(q)
        if volume >= MIN_DAILY_VOLUME and volume > best_volume:
            best, best_quote, best_volume = t, q, volume
    return best, best_quote


def financial_volume(quote: dict[str, Any]) -> float:
    return float(quote.get("volume") or 0) * float(quote.get("preco") or 0)


def fair_price(val: dict[str, Any]) -> float | None:
    prices = []
    for name in ("preco_graham", "preco_bazin"):
        if val.get(name):
            prices.append(val[name])
    return sum(prices) / len(prices) if prices else None


def opportunity_score(note: float | None, discount: float | None) -> float:
    """0–100: quality (indicator note) plus price (discount to the fair price, capped at ±50%;
    without a fair price the price part is neutral)."""
    price_part = 50.0
    if discount is not None:
        price_part = min(max(discount, -50.0), 50.0) + 50
    return round(QUALITY_WEIGHT * (note or 0) + (1 - QUALITY_WEIGHT) * price_part, 1)


def sector_median(rows: list[dict[str, Any]]) -> dict[str, float | None]:
    output: dict[str, float | None] = {}
    for key in COMPARED:
        values = [r[key] for r in rows if r.get(key) is not None]
        output[key] = round(median(values), 2) if values else None
    return output


def _round(v: Any) -> float | None:
    return round(v, 2) if isinstance(v, int | float) else None
