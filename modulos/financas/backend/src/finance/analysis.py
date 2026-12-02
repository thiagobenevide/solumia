"""Company analysis: yearly indicators from the financial statements (income statement, balance
sheet and cash flow, in thousands of R$ or whatever unit the user prefers, as long as it is the same
everywhere), vertical and horizontal analysis of the income statement, questionnaire score and
automatic checks, which together give the investment verdict. Also the portfolio: positions,
average price, result and dividends from the trades."""

import math
from collections import defaultdict
from typing import Any

from finance.cvm import base_ticker
from finance.patterns import FIT, WATCH
from finance.warehouse import Invalid, Warehouse

# accounts accepted in each year of `demonstrativos`
ACCOUNTS = [
    # DRE
    "receita_liquida",
    "custo",
    "lucro_bruto",
    "despesas_operacionais",
    "ebit",
    "depreciacao",
    "resultado_financeiro",
    "lucro_antes_ir",
    "ir_csll",
    "lucro_liquido",
    # balance sheet
    "ativo_total",
    "ativo_circulante",
    "caixa",
    "passivo_circulante",
    "divida_bruta",
    "patrimonio_liquido",
    # cash flow and shareholders
    "fco",
    "capex",
    "dividendos",
    "acoes",
]
DRE_VERTICAL = [
    "receita_liquida",
    "custo",
    "lucro_bruto",
    "despesas_operacionais",
    "ebit",
    "resultado_financeiro",
    "lucro_antes_ir",
    "ir_csll",
    "lucro_liquido",
]


def _div(a: float | None, b: float | None, scale: float = 1) -> float | None:
    if a is None or not b:
        return None
    return round(a / b * scale, 2)


def clean_statements(items: list[Any]) -> list[dict[str, Any]]:
    years = {}
    for d in items:
        if not isinstance(d, dict) or "ano" not in d:
            raise Invalid("Cada demonstrativo precisa do ano")
        try:
            year = int(d["ano"])
            line: dict[str, Any] = {"ano": year}
            for c in ACCOUNTS:
                v = d.get(c)
                line[c] = None if v in (None, "") else float(v)
        except (TypeError, ValueError) as e:
            raise Invalid(f"Valor inválido no ano {d.get('ano')}") from e
        years[year] = line
    return [years[a] for a in sorted(years)]


def _complete(d: dict[str, Any]) -> dict[str, Any]:
    """Derives what is missing (gross profit, EBIT) when it can be computed."""
    d = dict(d)
    if d["lucro_bruto"] is None and d["receita_liquida"] is not None and d["custo"] is not None:
        d["lucro_bruto"] = d["receita_liquida"] - abs(d["custo"])
    if (
        d["ebit"] is None
        and d["lucro_bruto"] is not None
        and d["despesas_operacionais"] is not None
    ):
        d["ebit"] = d["lucro_bruto"] - abs(d["despesas_operacionais"])
    return d


def indicators_year(
    d: dict[str, Any], ant: dict[str, Any] | None, company: dict[str, Any]
) -> dict[str, Any]:
    d = _complete(d)
    rec, ll, pl = d["receita_liquida"], d["lucro_liquido"], d["patrimonio_liquido"]
    ebitda = d["ebit"] + abs(d["depreciacao"] or 0) if d["ebit"] is not None else None
    div_liq = d["divida_bruta"] - (d["caixa"] or 0) if d["divida_bruta"] is not None else None
    fcl = d["fco"] - abs(d["capex"] or 0) if d["fco"] is not None else None
    nopat = d["ebit"] * 0.66 if d["ebit"] is not None else None
    capital = (pl or 0) + (div_liq or 0)
    actions = d["acoes"] or company["acoes"] or None
    i: dict[str, Any] = {
        "ano": d["ano"],
        "ebitda": ebitda,
        "divida_liquida": div_liq,
        "fcl": fcl,
        "margem_bruta": _div(d["lucro_bruto"], rec, 100),
        "margem_ebit": _div(d["ebit"], rec, 100),
        "margem_ebitda": _div(ebitda, rec, 100),
        "margem_liquida": _div(ll, rec, 100),
        "roe": _div(ll, pl, 100),
        "roa": _div(ll, d["ativo_total"], 100),
        "roic": _div(nopat, capital, 100) if capital > 0 else None,
        "giro_ativo": _div(rec, d["ativo_total"]),
        "liquidez_corrente": _div(d["ativo_circulante"], d["passivo_circulante"]),
        "divida_liquida_ebitda": _div(div_liq, ebitda),
        "divida_liquida_pl": _div(div_liq, pl),
        "payout": _div(d["dividendos"], ll, 100),
        "conversao_caixa": _div(d["fco"], ll, 100),
        "lpa": _div(ll, actions),
        "vpa": _div(pl, actions),
        "cresc_receita": None,
        "cresc_lucro": None,
    }
    # Banks and insurers (CVM chart without current assets/liabilities): EBITDA, gross margin, ROIC
    # and debt/EBITDA make no sense; what counts is ROE, P/E, P/B and dividends.
    sector = str(company.get("setor") or "").lower()
    i["financeira"] = d["ativo_circulante"] is None and any(
        s in sector for s in ("banco", "intermedia", "segurad", "arrendamento")
    )
    if i["financeira"] and rec is not None:
        for k in ("ebitda", "fcl", "margem_bruta", "margem_ebit", "margem_ebitda", "roic"):
            i[k] = None
        i["divida_liquida_ebitda"] = i["giro_ativo"] = None
    if ant:
        a = _complete(ant)
        if a["receita_liquida"]:
            i["cresc_receita"] = _div(
                (rec or 0) - a["receita_liquida"], abs(a["receita_liquida"]), 100
            )
        if a["lucro_liquido"]:
            i["cresc_lucro"] = _div((ll or 0) - a["lucro_liquido"], abs(a["lucro_liquido"]), 100)
    return i


def _cagr(primeiro: float | None, last: float | None, years: int) -> float | None:
    if not primeiro or not last or primeiro <= 0 or last <= 0 or years <= 0:
        return None
    return round(((last / primeiro) ** (1 / years) - 1) * 100, 2)


def valuation(
    company: dict[str, Any], ult: dict[str, Any] | None, ind: dict[str, Any] | None
) -> dict[str, Any]:
    preco = company["cotacao"] or None
    actions = (ult or {}).get("acoes") or company["acoes"] or None
    mcap = preco * actions if preco and actions else None
    ev = mcap + (ind["divida_liquida"] or 0) if mcap is not None and ind else None
    v: dict[str, Any] = {
        "cotacao": preco,
        "valor_mercado": round(mcap, 2) if mcap else None,
        "ev": round(ev, 2) if ev else None,
        "pl": _div(preco, ind["lpa"]) if ind else None,
        "pvp": _div(preco, ind["vpa"]) if ind else None,
        "ev_ebitda": _div(ev, ind["ebitda"]) if ind else None,
        "ev_ebit": _div(ev, (ult or {}).get("ebit")) if ind else None,
        "psr": _div(mcap, (ult or {}).get("receita_liquida")),
        "dy": _div((ult or {}).get("dividendos"), mcap, 100),
        "fcl_yield": _div(ind["fcl"], mcap, 100) if ind else None,
    }
    lpa, vpa = (ind or {}).get("lpa"), (ind or {}).get("vpa")
    # Graham: sqrt(22.5 · EPS · BVPS); Bazin: dividend per share / 6%
    v["preco_graham"] = (
        round((22.5 * lpa * vpa) ** 0.5, 2) if lpa and vpa and lpa > 0 and vpa > 0 else None
    )
    dpa = _div((ult or {}).get("dividendos"), actions)
    v["preco_bazin"] = round(dpa / 0.06, 2) if dpa else None
    v["preco_teto"] = company["preco_teto"] or None
    v["margem_seguranca"] = _div(
        (company["preco_teto"] - preco) if company["preco_teto"] and preco else None,
        company["preco_teto"],
        100,
    )
    return v


def clean_trailing(t: dict[str, Any] | None) -> dict[str, Any] | None:
    """The last 12 months line (CVM ITR) in the statements format, with its end date."""
    if not t or not t.get("periodo"):
        return None
    [line] = clean_statements([t])
    line["periodo"] = str(t["periodo"])
    return line


def current_basis(
    dem: list[dict[str, Any]],
    serie: list[dict[str, Any]],
    trailing: dict[str, Any] | None,
    company: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    """What today's price is measured against: the last 12 months up to the latest quarterly
    report when there is one, otherwise the last closed year. Returns (statement, indicators,
    the 12-month statement and indicators together for the app, or None)."""
    t = clean_trailing(trailing)
    if t is None:
        return dem[-1], serie[-1], None
    ind = indicators_year(t, None, company)
    ind["periodo"] = t["periodo"]
    return t, ind, {**t, **ind}


def summary_card(
    dem: list[dict[str, Any]],
    preco: float | None,
    sector: str = "",
    trailing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Yearly indicators, valuation and growth for the Market sheet (without a registered company:
    only the CVM statements and today's quote). Price multiples use the last 12 months (ITR)."""
    dem = clean_statements(dem)
    if not dem:
        return {
            "indicadores": [],
            "valuation": {},
            "cagr_receita": None,
            "cagr_lucro": None,
            "ultimos_12m": None,
        }
    company = {"acoes": 0, "setor": sector}
    serie = [indicators_year(d, dem[i - 1] if i else None, company) for i, d in enumerate(dem)]
    ult, ind, recent = current_basis(dem, serie, trailing, company)
    val = valuation({"cotacao": preco or 0, "acoes": 0, "preco_teto": 0}, ult, ind)
    years = len(dem) - 1
    return {
        "indicadores": serie,
        "ultimos_12m": recent,
        "valuation": val,
        "cagr_receita": _cagr(dem[0]["receita_liquida"], dem[-1]["receita_liquida"], years),
        "cagr_lucro": _cagr(dem[0]["lucro_liquido"], dem[-1]["lucro_liquido"], years),
    }


def run_checks(serie: list[dict[str, Any]], val: dict[str, Any]) -> list[dict[str, Any]]:
    """Objective quality and price rules; `ok` None when data is missing."""
    ult = serie[-1] if serie else {}
    ult5 = serie[-5:]

    def regra(nome: str, ok: bool | None, value: Any = None) -> dict[str, Any]:
        return {"nome": nome, "ok": ok, "valor": value}

    def todos(field: str, cond: Any) -> bool | None:
        vals = [s[field] for s in ult5 if s[field] is not None]
        return all(cond(v) for v in vals) if len(vals) >= 2 else None

    roe, ml, dle, lc = (
        ult.get("roe"),
        ult.get("margem_liquida"),
        ult.get("divida_liquida_ebitda"),
        ult.get("liquidez_corrente"),
    )
    return [
        regra("ROE acima de 15%", None if roe is None else roe >= 15, roe),
        regra("Margem líquida acima de 10%", None if ml is None else ml >= 10, ml),
        regra("Dívida líquida/EBITDA abaixo de 2,5", None if dle is None else dle <= 2.5, dle),
        regra("Liquidez corrente acima de 1", None if lc is None else lc >= 1, lc),
        regra("Lucro positivo em todos os últimos anos", todos("margem_liquida", lambda v: v > 0)),
        regra(
            "Receita crescendo na maioria dos anos",
            None
            if len([s for s in ult5 if s["cresc_receita"] is not None]) < 2
            else sum(1 for s in ult5 if (s["cresc_receita"] or 0) > 0) * 2
            > len([s for s in ult5 if s["cresc_receita"] is not None]),
        ),
        regra(
            "Lucro vira caixa (FCO ≥ 80% do lucro)",
            None if ult.get("conversao_caixa") is None else ult["conversao_caixa"] >= 80,
            ult.get("conversao_caixa"),
        ),
        regra("P/L entre 0 e 15", None if val["pl"] is None else 0 < val["pl"] <= 15, val["pl"]),
        regra("P/VP abaixo de 2", None if val["pvp"] is None else val["pvp"] <= 2, val["pvp"]),
        regra(
            "Dividend yield acima de 5%", None if val["dy"] is None else val["dy"] >= 5, val["dy"]
        ),
        regra(
            "Preço abaixo do preço teto",
            None if val["margem_seguranca"] is None else val["margem_seguranca"] >= 0,
            val["margem_seguranca"],
        ),
    ]


def note_questionnaire(
    perguntas: list[dict[str, Any]], respostas: dict[str, Any], target: str
) -> dict[str, Any]:
    valid = [p for p in perguntas if p["alvo"] == target]
    points = total = 0.0
    blocks: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    respondidas = 0
    for p in valid:
        r = respostas.get(p["id"])
        if r is None:
            continue
        note = min(max(float(r), 0), 5)
        respondidas += 1
        points += note * p["peso"]
        total += 5 * p["peso"]
        blocks[p["bloco"]][0] += note * p["peso"]
        blocks[p["bloco"]][1] += 5 * p["peso"]
    return {
        "nota": round(100 * points / total, 1) if total else None,
        "respondidas": respondidas,
        "total": len(valid),
        "blocos": {b: round(100 * v[0] / v[1], 1) if v[1] else None for b, v in blocks.items()},
    }


def verdict(note: float | None) -> str:
    if note is None:
        return "sem dados"
    return "apta para aporte" if note >= FIT else ("observar" if note >= WATCH else "evitar")


def analyze(arm: Warehouse, company: dict[str, Any]) -> dict[str, Any]:
    dem = clean_statements(company["demonstrativos"])
    serie = [indicators_year(d, dem[i - 1] if i else None, company) for i, d in enumerate(dem)]
    ult_d = dem[-1] if dem else None
    ult_i = serie[-1] if serie else None
    val = valuation(company, ult_d, ult_i)
    checks = run_checks(serie, val)
    avaliadas = [c for c in checks if c["ok"] is not None]
    note_auto = (
        round(100 * sum(1 for c in avaliadas if c["ok"]) / len(avaliadas), 1) if avaliadas else None
    )

    perguntas = arm.questionnaire()
    quest = note_questionnaire(perguntas, company["respostas"], "empresa")
    sector = next(
        (s for s in arm.todos("setores") if s["nome"].lower() == company["setor"].lower()), None
    )
    quest_sector = note_questionnaire(perguntas, sector["respostas"], "setor") if sector else None

    # weights: company questionnaire 50%, indicators 30%, sector 20% (redistributes what is missing)
    parts = [
        (quest["nota"], 0.5),
        (note_auto, 0.3),
        (quest_sector["nota"] if quest_sector else None, 0.2),
    ]
    weight = sum(p for n, p in parts if n is not None)
    final = round(sum(n * p for n, p in parts if n is not None) / weight, 1) if weight else None

    vertical = [
        {
            "ano": d["ano"],
            **{c: _div(_complete(d)[c], d["receita_liquida"], 100) for c in DRE_VERTICAL},
        }
        for d in dem
    ]
    years = len(dem) - 1
    return {
        "empresa": company,
        "contas": ACCOUNTS,
        "demonstrativos": dem,
        "indicadores": serie,
        "vertical": vertical,
        "valuation": val,
        "cagr_receita": _cagr(dem[0]["receita_liquida"], dem[-1]["receita_liquida"], years)
        if dem
        else None,
        "cagr_lucro": _cagr(dem[0]["lucro_liquido"], dem[-1]["lucro_liquido"], years)
        if dem
        else None,
        "checagens": checks,
        "nota_indicadores": note_auto,
        "questionario": quest,
        "setor": {"id": sector["id"], "nome": sector["nome"], **(quest_sector or {})}
        if sector
        else None,
        "nota_final": final,
        "veredito": verdict(final),
    }


def ranking(arm: Warehouse) -> list[dict[str, Any]]:
    output = []
    for e in arm.todos("empresas"):
        try:
            a = analyze(arm, e)
        except Invalid:
            continue
        ult = a["indicadores"][-1] if a["indicadores"] else {}
        output.append(
            {
                "id": e["id"],
                "ticker": e["ticker"],
                "nome": e["nome"],
                "setor": e["setor"],
                "status": e["status"],
                "cotacao": e["cotacao"],
                "nota_final": a["nota_final"],
                "veredito": a["veredito"],
                "roe": ult.get("roe"),
                "margem_liquida": ult.get("margem_liquida"),
                "pl": a["valuation"]["pl"],
                "pvp": a["valuation"]["pvp"],
                "dy": a["valuation"]["dy"],
                "margem_seguranca": a["valuation"]["margem_seguranca"],
            }
        )
    output.sort(key=lambda r: -(r["nota_final"] or -1))
    return output


def sector_analysis(arm: Warehouse, sector: dict[str, Any]) -> dict[str, Any]:
    q = note_questionnaire(arm.questionnaire(), sector["respostas"], "setor")
    empresas = [r for r in ranking(arm) if r["setor"].lower() == sector["nome"].lower()]
    return {
        "setor": sector,
        "questionario": q,
        "veredito": verdict(q["nota"]),
        "empresas": empresas,
    }


def portfolio_tickers(arm: Warehouse) -> list[str]:
    """Every share ever traded (fractional KLBN3F counts as KLBN3), for the live quotes."""
    tickers = set()
    for o in arm.todos("operacoes"):
        tickers.add(base_ticker(o["ticker"]))
    return sorted(tickers)


def portfolio(arm: Warehouse, quotes: dict[str, float] | None = None) -> dict[str, Any]:
    """Positions by share: the fractional lot (KLBN3F) is the same share in custody, so it joins
    KLBN3 in the average price. `quotes` (live) wins over the price stored in the company."""
    quotes = quotes or {}
    cotacoes = {base_ticker(e["ticker"]): e for e in arm.todos("empresas")}
    pos: dict[str, dict[str, float]] = defaultdict(
        lambda: {
            "quantidade": 0.0,
            "custo": 0.0,
            "realizado": 0.0,
            "proventos": 0.0,
            "aportado": 0.0,
        }
    )
    for o in sorted(arm.todos("operacoes"), key=lambda o: o["data"] or ""):
        p = pos[base_ticker(o["ticker"])]
        if o["tipo"] == "compra":
            total = o["quantidade"] * o["preco"] + o["taxas"]
            p["quantidade"] += o["quantidade"]
            p["custo"] += total
            p["aportado"] += total
        else:
            if p["quantidade"] <= 0:
                continue
            medio = p["custo"] / p["quantidade"]
            qtd = min(o["quantidade"], p["quantidade"])
            p["realizado"] += qtd * (o["preco"] - medio) - o["taxas"]
            p["quantidade"] -= qtd
            p["custo"] -= qtd * medio
    for pr in arm.todos("proventos"):
        pos[base_ticker(pr["ticker"])]["proventos"] += pr["valor"]

    items = []
    for ticker, p in pos.items():
        e = cotacoes.get(ticker)
        preco = quotes.get(ticker) or (e["cotacao"] if e and e["cotacao"] else None)
        medio = p["custo"] / p["quantidade"] if p["quantidade"] > 0 else None
        current = preco * p["quantidade"] if preco is not None else p["custo"]
        items.append(
            {
                "ticker": ticker,
                "empresa_id": e["id"] if e else None,
                "setor": e["setor"] if e else "",
                "quantidade": round(p["quantidade"], 6),
                "preco_medio": round(medio, 4) if medio else None,
                "cotacao": preco,
                "custo": round(p["custo"], 2),
                "valor_atual": round(current, 2),
                "resultado_aberto": round(current - p["custo"], 2),
                "rentabilidade": _div(current - p["custo"], p["custo"], 100),
                "realizado": round(p["realizado"], 2),
                "proventos": round(p["proventos"], 2),
                "yield_on_cost": _div(p["proventos"], p["aportado"], 100),
            }
        )
    total = sum(i["valor_atual"] for i in items if i["quantidade"] > 0)
    by_sector: dict[str, float] = defaultdict(float)
    for i in items:
        i["peso"] = _div(i["valor_atual"], total, 100) if i["quantidade"] > 0 else 0.0
        if i["quantidade"] > 0:
            by_sector[i["setor"] or "Sem setor"] += i["valor_atual"]
            company = cotacoes.get(i["ticker"])
            i["recomendacao"] = buy_advice(arm, i, company)
    items.sort(key=lambda i: -i["valor_atual"])
    cost = sum(i["custo"] for i in items if i["quantidade"] > 0)
    dividends_month: dict[str, float] = defaultdict(float)
    for pr in arm.todos("proventos"):
        dividends_month[(pr["data"] or "")[:7]] += pr["valor"]
    return {
        "posicoes": items,
        "por_setor": [
            {"setor": s, "valor": round(v, 2), "pct": _div(v, total, 100)}
            for s, v in sorted(by_sector.items(), key=lambda kv: -kv[1])
        ],
        "proventos_mes": [
            {"mes": m, "valor": round(v, 2)} for m, v in sorted(dividends_month.items())
        ],
        "totais": {
            "valor_atual": round(total, 2),
            "custo": round(cost, 2),
            "resultado_aberto": round(total - cost, 2),
            "rentabilidade": _div(total - cost, cost, 100),
            "realizado": round(sum(i["realizado"] for i in items), 2),
            "proventos": round(sum(i["proventos"] for i in items), 2),
        },
    }


# ---------- second opinion on buying more ----------

MAX_WEIGHT = 25.0  # % of the portfolio in one share before advising to wait
PM_CUTS = (5, 10, 20)  # average price cuts offered as buy options (%)


def buy_options(quantidade: float, custo: float, preco: float | None) -> list[dict[str, Any]]:
    """Shares to buy at today's price to cut the average price by each step: from
    (C + q·P) / (Q + q) = alvo comes q = (C − alvo·Q) / (alvo − P)."""
    options: list[dict[str, Any]] = []
    if not preco or quantidade <= 0:
        return options
    medio = custo / quantidade
    for cut in PM_CUTS:
        alvo = medio * (1 - cut / 100)
        if alvo <= preco:
            break
        q = math.ceil((custo - alvo * quantidade) / (alvo - preco))
        options.append(
            {
                "reducao_pct": cut,
                "quantidade": q,
                "valor": round(q * preco, 2),
                "novo_pm": round((custo + q * preco) / (quantidade + q), 4),
            }
        )
    return options


def fair_price_reason(preco: float, val: dict[str, Any]) -> tuple[str, str]:
    """Where today's price sits against Graham and Bazin (CVM data, not the person's ceiling)."""
    fair = []
    for name in ("preco_graham", "preco_bazin"):
        if val.get(name):
            fair.append(val[name])
    if not fair:
        return "sem_preco_justo", "Sem preço justo objetivo (falta lucro, patrimônio ou dividendo)."
    text = " e ".join(_money(v) for v in fair)
    if preco <= min(fair):
        return "barato", f"Cotação {_money(preco)} abaixo do preço justo (Graham/Bazin: {text})."
    if preco > max(fair):
        return "caro", f"Cotação {_money(preco)} acima do preço justo (Graham/Bazin: {text})."
    return "neutro", f"Cotação {_money(preco)} entre os preços justos (Graham/Bazin: {text})."


def _money(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def buy_advice(
    arm: Warehouse, item: dict[str, Any], company: dict[str, Any] | None
) -> dict[str, Any]:
    """An impartial second opinion on buying more of a position, from facts only: CVM indicators,
    Graham/Bazin fair prices, today's quote, average price and portfolio weight. The person's
    questionnaire and price ceiling stay out of the decision and are shown apart (`sua_visao`),
    so the advice does not echo their own bias. The decision is always the person's."""
    preco, medio = item["cotacao"], item["preco_medio"]
    reasons: list[str] = []
    result: dict[str, Any] = {
        "acao": "sem análise",
        "motivos": reasons,
        "opcoes": buy_options(item["quantidade"], item["custo"], preco),
        "nota_indicadores": None,
        "sua_visao": None,
    }
    if not preco or not medio:
        reasons.append("Sem cotação de mercado agora: não dá para avaliar a compra.")
        return result
    gap = (preco / medio - 1) * 100
    if gap < 0:
        reasons.append(f"Cotação {abs(gap):.1f}% abaixo do seu preço médio: comprar baixa o PM.")
    else:
        reasons.append(f"Cotação {gap:.1f}% acima do seu preço médio: comprar sobe o PM.")
    if not company or not clean_statements(company["demonstrativos"]):
        reasons.append(
            "Empresa sem demonstrativos: cadastre-a e importe da CVM para ter os indicadores."
        )
        return result

    # the person's ceiling is left out on purpose: only market and CVM data decide
    a = analyze(arm, {**company, "cotacao": preco, "preco_teto": 0})
    note = a["nota_indicadores"]
    result["nota_indicadores"] = note
    result["sua_visao"] = {
        "nota": a["nota_final"],
        "veredito": a["veredito"],
        "preco_teto": company["preco_teto"] or None,
    }
    failed = [c["nome"] for c in a["checagens"] if c["ok"] is False]
    if failed:
        reasons.append("Não passa em: " + "; ".join(failed[:4]) + ".")
    price_level, price_text = fair_price_reason(preco, a["valuation"])
    reasons.append(price_text)
    if item["peso"] and item["peso"] > MAX_WEIGHT:
        reasons.append(
            f"Já pesa {item['peso']:.1f}% da carteira (limite sugerido {MAX_WEIGHT:.0f}%)."
        )

    result["acao"] = opinion(note, price_level, (item["peso"] or 0) > MAX_WEIGHT)
    if result["acao"] == "não comprar":
        reasons.append(
            f"Indicadores fracos (nota {note:.0f}): baixar o PM de uma empresa fraca aumenta a "
            "exposição ao problema."
        )
    return result


def opinion(note: float | None, price_level: str, overweight: bool = False) -> str:
    """Objective call from the indicator note and where the price sits against Graham/Bazin."""
    if note is None:
        return "sem análise"
    if note < WATCH:
        return "não comprar"
    if price_level == "caro" or overweight:
        return "aguardar"
    if note >= FIT and price_level == "barato":
        return "comprar"
    return "comprar com cautela"


def checks_note(checks: list[dict[str, Any]]) -> float | None:
    """Share of the objective checks passed (0–100); checks without data do not count."""
    rated = [c for c in checks if c["ok"] is not None]
    if not rated:
        return None
    return round(100 * sum(1 for c in rated if c["ok"]) / len(rated), 1)
