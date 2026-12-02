"""REITs linked to a company by the CVM quarterly REIT report (informe trimestral): funds that hold
the company's shares or bonds (matched by CNPJ, exact) and funds whose buildings or lease
contracts name the company (matched by name, so they say "conferir"). CRIs cannot be linked: the
report names only the securitizer, never the debtor. Only the last quarter of each fund counts."""

import re
from datetime import date
from typing import Any

from finance.cvm import CVM, NICKNAMES, ErrorCVM, _memo, _norm, _num

DOC = "FII_INF_TRIMESTRAL"
SOURCE = "CVM - Informe trimestral de FII"
MAX_FUNDS = 6
# A one-word name ("Vale", "Natura") is also a place or a word: it counts only opening the text or
# right after a tenant word ("CD GPA", "Agência Itaú", "Locatária: Ambev"), and never followed by
# do/da/de ("Vale do Sol").
_PLACE_AFTER = re.compile(r"\s+(do|da|dos|das|de)\b")
_TENANT_BEFORE = re.compile(
    r"(^|\b(cd|centro de distribuicao|loja|agencia|galpao|unidade|locataria|locatario|inquilina"
    r"|inquilino)[\s:.-]*)$"
)


def find(cvm: CVM, company: dict[str, Any], name: str) -> list[dict[str, Any]]:
    """Impact map nodes (tipo fii_*) for the listed REITs tied to the company, strongest first."""
    key = ("fii_links", str(cvm.pasta), company["cnpj"], name)
    return _memo(key, lambda: _find(cvm, company, name))


def _find(cvm: CVM, company: dict[str, Any], name: str) -> list[dict[str, Any]]:
    try:
        year = cvm._year_existente(DOC, date.today().year)
        zf = cvm._zip(DOC, year)
    except ErrorCVM:
        return []
    funds = listed_funds(cvm)
    target = _digits(company["cnpj"])
    patterns = name_patterns(company, name)
    found: dict[str, dict[str, Any]] = {}
    for cnpj, (ref, rows) in _latest(cvm._lines(zf, f"fii_ativo_{year}"), "CNPJ_Emissor", target):
        for r in rows:
            _add(found, funds.get(_digits(cnpj)), share_fact(r, ref), 1.0)
    for cnpj, (ref, rows) in _latest(cvm._lines(zf, f"fii_imovel_{year}"), "Nome_Imovel", patterns):
        for r in rows:
            weight = _share(r.get("Percentual_Receitas_FII"))
            _add(found, funds.get(_digits(cnpj)), building_fact(r, ref, weight), weight)
    contracts = cvm._lines(zf, "renda_acabado_contrato")
    for cnpj, (ref, rows) in _latest(contracts, "Caracteristicas_Contratuais", patterns):
        for r in rows:
            _add(found, funds.get(_digits(cnpj)), contract_fact(r, ref), 0.0)
    nodes = list(found.values())
    nodes.sort(key=lambda n: -n["_peso"])
    for n in nodes:
        n["forca"] = _strength(n.pop("_peso"))
        n["fatos"] = n["fatos"][:5]
    return nodes[:MAX_FUNDS]


def listed_funds(cvm: CVM) -> dict[str, dict[str, Any]]:
    """Fund CNPJ (digits) → the REIT in the search index: only funds with a B3 ticker matter."""
    funds = {}
    for x in cvm.indice():
        if x["tipo"] == "fii" and x["tickers"]:
            funds[_digits(x["cnpj"])] = x
    return funds


def name_patterns(company: dict[str, Any], name: str) -> list[re.Pattern[str]]:
    names = {_norm(name)}
    for nickname, ticker in NICKNAMES.items():
        if ticker in company["tickers"]:
            names.add(_norm(nickname))
    patterns = []
    for n in names:
        if len(n) >= 3:
            patterns.append(re.compile(rf"\b{re.escape(n)}\b"))
    return patterns


def matches(text: str, patterns: list[re.Pattern[str]]) -> bool:
    t = _norm(text)
    for p in patterns:
        for m in p.finditer(t):
            if " " in p.pattern or _one_word_tenant(t, m):
                return True
    return False


def _one_word_tenant(text: str, m: re.Match[str]) -> bool:
    before = text[: m.start()].rstrip(" -:")
    return bool(_TENANT_BEFORE.search(before)) and not _PLACE_AFTER.match(text, m.end())


Rows = list[dict[str, str]]


def _latest(rows: Any, field: str, target: Any) -> list[tuple[str, tuple[str, Rows]]]:
    """Per fund, the rows of its last quarter whose `field` hits the target (a CNPJ or names)."""
    out: dict[str, tuple[str, Rows]] = {}
    for r in rows:
        fund, ref = r["CNPJ_Fundo_Classe"], r["Data_Referencia"]
        current = out.get(fund)
        if current is None or ref > current[0]:
            current = (ref, [])
            out[fund] = current
        if ref == current[0] and _hit(r.get(field) or "", target):
            current[1].append(r)
    result = []
    for fund, (ref, hits) in out.items():
        if hits:
            result.append((fund, (ref, hits)))
    return result


def _hit(value: str, target: Any) -> bool:
    if isinstance(target, str):
        return bool(target) and _digits(value) == target
    return matches(value, target)


def _add(
    found: dict[str, dict[str, Any]],
    fund: dict[str, Any] | None,
    fact: dict[str, Any],
    weight: float,
) -> None:
    if fund is None:
        return
    ticker = fund["tickers"][0]
    node = found.get(ticker)
    if node is None:
        node = {
            "nome": fund["nome"],
            "ticker": ticker,
            "tipo": fund_kind(fund),
            "relacao": "",
            "impacto": "neutro",
            "fatos": [],
            "origem": "cvm",
            "_peso": 0.0,
        }
        found[ticker] = node
    node["fatos"].append(fact)
    node["_peso"] += weight
    if fact["_ligacao"] == "acoes":
        node["relacao"] = "O fundo tem ativos emitidos pela empresa (informe trimestral da CVM)."
    elif not node["relacao"]:
        node["relacao"] = "A empresa aparece como inquilina em imóvel do fundo (informe da CVM)."
    fact.pop("_ligacao")


def fund_kind(fund: dict[str, Any]) -> str:
    mandate = _norm(fund.get("atividade") or "")
    if "titulos" in mandate:
        return "fii_papel"
    if "hibrido" in mandate:
        return "fii_hibrido"
    return "fii_tijolo"


def share_fact(r: dict[str, str], ref: str) -> dict[str, Any]:
    code = r.get("Codigo_Acao") or r.get("Tipo") or "ativos"
    value = _num(r.get("Valor") or "") or 0
    text = f"Tem {code} da empresa: R$ {value / 1e6:.1f} mi no fim do trimestre."
    return _fact(text, f"Carteira do fundo: {r.get('Emissor') or code}", r, ref, "acoes")


def building_fact(r: dict[str, str], ref: str, weight: float) -> dict[str, Any]:
    text = f"Imóvel \"{r['Nome_Imovel']}\""
    if weight:
        text += f": {weight * 100:.0f}% da receita do fundo"
    return _fact(text + ".", f"Imóvel {r['Nome_Imovel']} (nome bate com a empresa, conferir)", r,
                 ref, "imovel")


def contract_fact(r: dict[str, str], ref: str) -> dict[str, Any]:
    building = r.get("Nome_Endereco_Imovel") or "-"
    excerpt = " ".join((r.get("Caracteristicas_Contratuais") or "").split())[:180]
    return _fact(f"Contrato de locação ({building}): {excerpt}",
                 f"Contrato do imóvel {building} cita a empresa (conferir)", r, ref, "contrato")


def _fact(text: str, title: str, r: dict[str, str], ref: str, link: str) -> dict[str, Any]:
    cnpj = _digits(r["CNPJ_Fundo_Classe"]).zfill(14)
    return {
        "texto": text,
        "conferir": False,
        "titulo": title,
        "fonte": SOURCE,
        "data": ref,
        "url": "https://fnet.bmfbovespa.com.br/fnet/publico/abrirGerenciadorDocumentosCVM"
        f"?cnpjFundo={cnpj}",
        "_ligacao": link,
    }


def merge(nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The LLM's nodes plus the CVM ones: a REIT the LLM already named gets the CVM facts first."""
    by_ticker = {}
    for n in nodes:
        if n["ticker"]:
            by_ticker[n["ticker"]] = n
    for link in links:
        node = by_ticker.get(link["ticker"])
        if node is not None:
            node["fatos"] = (link["fatos"] + node["fatos"])[:6]
            node["tipo"] = link["tipo"]
            node["origem"] = "cvm"
            continue
        nodes.append({"id": f"n{len(nodes) + 1}", **link})
    return nodes


def _digits(v: str) -> str:
    return re.sub(r"\D", "", v or "").lstrip("0")


def _share(v: Any) -> float:
    """Share of the fund's revenue: CVM sends a fraction (0.15) or, in some reports, a % (15)."""
    x = _num(v or "") or 0.0
    return x / 100 if x > 1 else x


def _strength(weight: float) -> int:
    if weight >= 0.2:
        return 3
    if weight >= 0.05:
        return 2
    return 1
