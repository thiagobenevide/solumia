"""Market and official data: stocks (CVM: registration, income statement, links) and REITs (monthly
report), no network."""

import csv
import io
import time
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from conftest import AUTH_HEADERS, CLIENT_API_KEY
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app
from finance.cvm import CVM, fii, ticker_of_isin

ANO = date.today().year


def _csv(cab: list[str], linhas: list[list[str]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(cab)
    w.writerows(linhas)
    return buf.getvalue().encode("latin-1")


def _zip(destino: Path, arquivos: dict[str, bytes]) -> None:
    with zipfile.ZipFile(destino, "w") as z:
        for name, content in arquivos.items():
            z.writestr(name, content)


DEM = [
    "CNPJ_CIA",
    "DT_REFER",
    "VERSAO",
    "DENOM_CIA",
    "CD_CVM",
    "GRUPO_DFP",
    "MOEDA",
    "ESCALA_MOEDA",
    "ORDEM_EXERC",
    "DT_INI_EXERC",
    "DT_FIM_EXERC",
    "CD_CONTA",
    "DS_CONTA",
    "VL_CONTA",
    "ST_CONTA_FIXA",
]


def _accounts(ano: int, ordem: str, contas: list[tuple[str, str, float]]) -> list[list[str]]:
    return [
        [
            "11.111.111/0001-11",
            f"{ano}-12-31",
            "1",
            "EMPRESA X",
            "009999",
            "g",
            "REAL",
            "MIL",
            ordem,
            f"{ano}-01-01",
            f"{ano}-12-31",
            c,
            d,
            str(v),
            "S",
        ]
        for c, d, v in contas
    ]


LUCRO, PL = "Lucro/Prejuízo Consolidado do Período", "Patrimônio Líquido Consolidado"


def _itr(
    ref: str, ordem: str, ini: str, fim: str, contas: list[tuple[str, str, float]]
) -> list[list[str]]:
    rows = []
    for c, d, v in contas:
        rows.append(
            ["11.111.111/0001-11", ref, "1", "EMPRESA X", "009999", "g", "REAL", "MIL", ordem,
             ini, fim, c, d, str(v), "S"]
        )
    return rows


def _itr_files() -> dict[str, bytes]:
    """September report of this year (plus an older June one that must be ignored)."""
    sep, prev = f"{ANO}-09-30", f"{ANO - 1}-09-30"
    dre = (
        _itr(sep, "ÚLTIMO", f"{ANO}-01-01", sep, [("3.01", "Receita", 900.0), ("3.11", LUCRO, 90)])
        + _itr(sep, "ÚLTIMO", f"{ANO}-07-01", sep, [("3.01", "Receita", 300.0)])
        + _itr(sep, "PENÚLTIMO", f"{ANO - 1}-01-01", prev,
               [("3.01", "Receita", 700.0), ("3.11", LUCRO, 60.0)])
        + _itr(f"{ANO}-06-30", "ÚLTIMO", f"{ANO}-01-01", f"{ANO}-06-30", [("3.01", "Receita", 5.0)])
    )
    bpp = _itr(sep, "ÚLTIMO", "", sep, [("2.03", PL, 600.0), ("2.01.04", "Emprést CP", 50.0)])
    bpp += _itr(sep, "PENÚLTIMO", "", f"{ANO - 1}-12-31", [("2.03", PL, 1.0)])
    dfc = _itr(sep, "ÚLTIMO", f"{ANO}-01-01", sep, [("6.01", "FCO", 250.0)])
    dfc += _itr(sep, "PENÚLTIMO", f"{ANO - 1}-01-01", prev, [("6.01", "FCO", 200.0)])
    return {
        f"itr_cia_aberta_DRE_con_{ANO}.csv": _csv(DEM, dre),
        f"itr_cia_aberta_BPA_con_{ANO}.csv": _csv(DEM, []),
        f"itr_cia_aberta_BPP_con_{ANO}.csv": _csv(DEM, bpp),
        f"itr_cia_aberta_DFC_MI_con_{ANO}.csv": _csv(DEM, dfc),
    }


@pytest.fixture
def pasta(tmp_path: Path) -> Path:
    cvm = tmp_path / "cvm"
    cvm.mkdir()
    # every year the route can ask for: nothing goes to the network
    for a in range(ANO - 6, ANO + 1):
        dre = _accounts(a, "ÚLTIMO", [("3.01", "Receita", 1000.0 + a), ("3.11", LUCRO, 100.0)])
        bpp = _accounts(
            a,
            "ÚLTIMO",
            [
                ("2.03", PL, 500.0),
                ("2.01.04", "Emprést CP", 50.0),
                ("2.02.01", "Emprést LP", 150.0),
            ],
        )
        dfc = _accounts(
            a,
            "ÚLTIMO",
            [
                ("6.01", "FCO", 300.0),
                ("6.02.01", "Aquisição de imobilizado", -80.0),
                ("6.03.02", "Dividendos pagos", -40.0),
            ],
        )
        idx = _csv(
            [
                "CNPJ_CIA",
                "DT_REFER",
                "VERSAO",
                "DENOM_CIA",
                "CD_CVM",
                "CATEG_DOC",
                "ID_DOC",
                "DT_RECEB",
                "LINK_DOC",
            ],
            [
                [
                    "11.111.111/0001-11",
                    f"{a}-12-31",
                    "1",
                    "EMPRESA X",
                    "009999",
                    "DFP",
                    "1",
                    f"{a + 1}-03-01",
                    f"http://www.rad.cvm.gov.br/dfp{a}",
                ]
            ],
        )
        _zip(
            cvm / f"dfp_cia_aberta_{a}.zip",
            {
                f"dfp_cia_aberta_{a}.csv": idx,
                f"dfp_cia_aberta_DRE_con_{a}.csv": _csv(DEM, dre),
                f"dfp_cia_aberta_BPA_con_{a}.csv": _csv(DEM, []),
                f"dfp_cia_aberta_BPP_con_{a}.csv": _csv(DEM, bpp),
                f"dfp_cia_aberta_DFC_MI_con_{a}.csv": _csv(DEM, dfc),
            },
        )
        itr = {f"itr_cia_aberta_{a}.csv": idx}
        if a == ANO:
            itr.update(_itr_files())
        _zip(cvm / f"itr_cia_aberta_{a}.zip", itr)
        _zip(
            cvm / f"ipe_cia_aberta_{a}.zip",
            {
                f"ipe_cia_aberta_{a}.csv": _csv(
                    [
                        "CNPJ_Companhia",
                        "Nome_Companhia",
                        "Codigo_CVM",
                        "Data_Referencia",
                        "Categoria",
                        "Tipo",
                        "Especie",
                        "Assunto",
                        "Data_Entrega",
                        "Tipo_Apresentacao",
                        "Protocolo_Entrega",
                        "Versao",
                        "Link_Download",
                    ],
                    [
                        [
                            "11.111.111/0001-11",
                            "EMPRESA X",
                            "9999",
                            f"{a}-08-01",
                            "Dados Econômico-Financeiros",
                            "Release",
                            "",
                            f"Resultado 2T{a % 100}",
                            f"{a}-08-05",
                            "",
                            "",
                            "1",
                            f"https://www.rad.cvm.gov.br/ipe{a}",
                        ]
                    ],
                )
            },
        )
        _zip(
            cvm / f"inf_mensal_fii_{a}.zip",
            {
                f"inf_mensal_fii_geral_{a}.csv": _csv(
                    [
                        "CNPJ_Fundo_Classe",
                        "Data_Referencia",
                        "Codigo_ISIN",
                        "Nome_Fundo_Classe",
                        "Segmento_Atuacao",
                        "Mandato",
                        "Tipo_Gestao",
                        "Nome_Administrador",
                        "Site",
                        "Data_Funcionamento",
                    ],
                    [
                        [
                            "22.222.222/0001-22",
                            f"{a}-09-01",
                            "BRFUNDCTF001",
                            "FII FUNDO",
                            "Logística",
                            "Renda",
                            "Ativa",
                            "ADM",
                            "www.adm.com",
                            "2015-01-01",
                        ]
                    ],
                ),
                f"inf_mensal_fii_complemento_{a}.csv": _csv(
                    [
                        "CNPJ_Fundo_Classe",
                        "Data_Referencia",
                        "Patrimonio_Liquido",
                        "Cotas_Emitidas",
                        "Valor_Patrimonial_Cotas",
                        "Percentual_Dividend_Yield_Mes",
                        "Percentual_Rentabilidade_Efetiva_Mes",
                        "Total_Numero_Cotistas",
                        "Percentual_Despesas_Taxa_Administracao",
                    ],
                    [
                        [
                            "22.222.222/0001-22",
                            f"{a}-{m:02d}-01",
                            "1000000",
                            "100000",
                            "10.0",
                            "0.0085",
                            "0.01",
                            "5000",
                            "0.001",
                        ]
                        for m in range(1, 10)
                    ],
                ),
                f"inf_mensal_fii_ativo_passivo_{a}.csv": _csv(
                    [
                        "CNPJ_Fundo_Classe",
                        "Data_Referencia",
                        "Imoveis_Renda_Acabados",
                        "CRI",
                        "Disponibilidades",
                    ],
                    [["22.222.222/0001-22", f"{a}-09-01", "700000", "250000", "50000"]],
                ),
            },
        )
    _zip(
        cvm / f"fca_cia_aberta_{ANO}.zip",
        {
            f"fca_cia_aberta_valor_mobiliario_{ANO}.csv": _csv(
                ["CNPJ_Companhia", "Codigo_Negociacao", "Data_Fim_Negociacao"],
                [["11.111.111/0001-11", "EMPX3", ""], ["11.111.111/0001-11", "EMPX4", ""]],
            ),
            f"fca_cia_aberta_geral_{ANO}.csv": _csv(
                [
                    "CNPJ_Companhia",
                    "Nome_Empresarial",
                    "Codigo_CVM",
                    "Setor_Atividade",
                    "Descricao_Atividade",
                    "Pagina_Web",
                    "Situacao_Registro_CVM",
                ],
                [
                    [
                        "11.111.111/0001-11",
                        "EMPRESA X S.A.",
                        "009999",
                        "Energia",
                        "Geração",
                        "ri.x.com",
                        "Ativo",
                    ]
                ],
            ),
        },
    )
    fund, other = "22.222.222/0001-22", "33.333.333/0001-33"
    _zip(
        cvm / f"inf_trimestral_fii_{ANO}.zip",
        {
            f"inf_trimestral_fii_ativo_{ANO}.csv": _csv(
                ["CNPJ_Fundo_Classe", "Data_Referencia", "Tipo", "Emissor", "CNPJ_Emissor",
                 "Codigo_Acao", "Valor"],
                [
                    [fund, f"{ANO}-03-31", "Ações", "EMPRESA X", "11111111000111", "EMPX4", "9e6"],
                    [fund, f"{ANO}-06-30", "Ações", "EMPRESA X", "11111111000111", "EMPX4", "2e6"],
                    [other, f"{ANO}-06-30", "CRI/CRA", "OPEA SEC", "2773542000122", "", "1e6"],
                ],
            ),
            f"inf_trimestral_fii_ativo_garantia_rentabilidade_{ANO}.csv": _csv(
                ["CNPJ_Fundo_Classe", "Data_Referencia", "Nome_Ativo"], []
            ),
            f"inf_trimestral_fii_imovel_{ANO}.csv": _csv(
                ["CNPJ_Fundo_Classe", "Data_Referencia", "Nome_Imovel", "Percentual_Receitas_FII"],
                [
                    [fund, f"{ANO}-06-30", "Galpão Empresa X - Cajamar", "0.3"],
                    [fund, f"{ANO}-06-30", "Empresa Xavante", "0.5"],
                ],
            ),
            f"inf_trimestral_fii_imovel_renda_acabado_contrato_{ANO}.csv": _csv(
                ["CNPJ_Fundo_Classe", "Data_Referencia", "Nome_Endereco_Imovel",
                 "Caracteristicas_Contratuais"],
                [
                    [fund, f"{ANO}-03-31", "Galpão", "Locatária: Empresa X, prazo 10 anos"],
                    [fund, f"{ANO}-06-30", "Galpão", "Locatária: outra empresa"],
                ],
            ),
        },
    )
    return tmp_path


def test_fii_links_from_quarterly_report(pasta: Path) -> None:
    from finance import fii_links

    c = CVM(pasta)
    [company] = c.fetch("EMPX4")
    [node] = fii_links.find(c, company, "Empresa X")
    assert node["ticker"] == "FUND11" and node["tipo"] == "fii_tijolo" and node["forca"] == 3
    # last quarter only (June): R$ 2 mi of shares and the building; the March contract is old
    assert [f["texto"] for f in node["fatos"]] == [
        "Tem EMPX4 da empresa: R$ 2.0 mi no fim do trimestre.",
        'Imóvel "Galpão Empresa X - Cajamar": 30% da receita do fundo.',
    ]
    assert node["fatos"][0]["url"].endswith("cnpjFundo=22222222000122")
    merged = fii_links.merge([{"id": "n1", "ticker": "FUND11", "fatos": [{"texto": "a"}]}], [node])
    assert len(merged) == 1 and merged[0]["fatos"][-1] == {"texto": "a"}


def test_reit_isin() -> None:
    assert ticker_of_isin("BRMXRFCTF008") == "MXRF11"
    assert ticker_of_isin("BRPETRACNPR6") == ""


def test_last_12_months_from_quarterly_report(pasta: Path) -> None:
    from finance import analysis

    c = CVM(pasta)
    t = c.trailing(9999)
    assert t is not None and t["periodo"] == f"{ANO}-09-30"
    # closed year + year to date − same months last year; balance sheet from September
    assert t["receita_liquida"] == 1000.0 + ANO - 1 + 900 - 700
    assert (t["lucro_liquido"], t["fco"]) == (130.0, 350.0)
    assert (t["patrimonio_liquido"], t["divida_bruta"]) == (600.0, 50.0)
    assert c.all_trailing(c.all_statements(3))[9999] == t
    card = analysis.summary_card(c.statements(9999), 10.0, "Energia", t)
    assert card["ultimos_12m"]["periodo"] == f"{ANO}-09-30"
    assert card["ultimos_12m"]["lucro_liquido"] == 130.0
    assert card["indicadores"][-1]["ano"] == ANO - 1  # the yearly series stays closed years


def test_company_statements_and_links(pasta: Path) -> None:
    c = CVM(pasta)
    [e] = c.fetch("EMPX4")
    assert (e["codigo_cvm"], e["tickers"]) == (9999, ["EMPX3", "EMPX4"])
    years = c.statements(9999)
    last = years[-1]
    assert last["receita_liquida"] == 1000.0 + last["ano"]
    assert (last["divida_bruta"], last["capex"], last["dividendos"]) == (200.0, 80.0, 40.0)
    docs = c.documentos(9999, "EMPX4")
    assert docs["anuais_dfp"] and docs["releases_e_comunicados"][0]["assunto"].startswith(
        "Resultado"
    )
    assert "codigoCVM=9999" in docs["paginas"]["cvm_rad"]


def test_suggest_while_typing(pasta: Path) -> None:
    c = CVM(pasta)
    # ticker prefix, name word, similar name and REIT together
    assert c.suggest("EMP")[0]["tickers"] == ["EMPX3", "EMPX4"]
    assert c.suggest("empresa")[0]["nome"] == "EMPRESA X S.A."
    assert c.suggest("emprsa x")[0]["tickers"] == ["EMPX3", "EMPX4"]
    assert c.suggest("FUND")[0] | {"tipo": "fii"} == c.suggest("FUND")[0]
    assert c.suggest("zzzz") == []


def test_fii(pasta: Path) -> None:
    f = fii(CVM(pasta), "FUND11")
    assert f["segmento"] == "Logística" and len(f["meses"]) == 12
    assert f["meses"][-1]["dy_mes_pct"] == 0.85  # the CVM fraction becomes %
    assert [x["item"] for x in f["composicao"]] == ["imóveis prontos para renda", "CRI", "caixa"]
    assert "cnpjFundo=22222222000122" in f["links"]["relatorios_fnet"]


class _InternetFalsa:
    async def use(self, nome: str, args: dict) -> dict:
        if nome == "mercado":
            return {"altas": [{"ticker": "EMPX4", "variacao_pct": 3.2}], "baixas": []}
        if nome == "noticias":
            return {"tema": args["tema"], "noticias": [{"titulo": "Ibovespa sobe"}]}
        if nome == "acoes":
            return {"cotacoes": {t: {"preco": 12.0, "variacao_pct": 1.0} for t in args["tickers"]}}
        return {"total_12m": 1.2, "dy_12m_pct": 10.0}


@pytest.fixture
def api(pasta: Path):
    s = Settings(client_api_keys=CLIENT_API_KEY, financas_dir=str(pasta))
    app = create_app(settings=s)
    app.state.internet = _InternetFalsa()
    # `with`: the app loop stays alive between requests and the background tasks finish
    with TestClient(app, headers=AUTH_HEADERS) as c:
        yield c


def _wait(api: TestClient, tid: str) -> dict:
    for _ in range(200):
        r = api.get(f"/api/financas/tarefas/{tid}").json()
        if r["estado"] != "rodando":
            return r
        time.sleep(0.02)
    raise AssertionError("tarefa não terminou")


def test_market_routes(api: TestClient) -> None:
    assert api.get("/api/financas/mercado/destaques").json()["altas"][0]["ticker"] == "EMPX4"
    assert api.get("/api/financas/mercado/noticias?tema=fiis").json()["tema"] == "fiis"
    action = _wait(
        api, api.post("/api/financas/mercado/ativo", json={"q": "empx4"}).json()["tarefa"]
    )
    assert action["estado"] == "pronto", action
    r = action["resultado"]
    assert (r["tipo"], r["ticker"], r["cotacao"]["preco"]) == ("acao", "EMPX4", 12.0)
    assert r["demonstrativos"] and r["documentos"]["releases_e_comunicados"]
    background = _wait(
        api, api.post("/api/financas/mercado/ativo", json={"q": "FUND11"}).json()["tarefa"]
    )
    assert background["resultado"]["tipo"] == "fii" and background["resultado"]["p_vp"] == 1.2
    # import the CVM income statement into the registered company
    emp = api.post("/api/financas/empresas", json={"ticker": "EMPX4"}).json()
    t = _wait(api, api.post(f"/api/financas/empresas/{emp['id']}/importar-cvm").json()["tarefa"])
    assert t["estado"] == "pronto" and t["resultado"]["empresa"]["nome"] == "EMPRESA X S.A."
    assert len(t["resultado"]["empresa"]["demonstrativos"]) >= 5
    assert (
        api.post("/api/financas/mercado/guardar", json={"url": "https://x.com/a"}).status_code
        == 422
    )


def test_pdf_from_inside_package_and_https_link() -> None:
    from finance.api import link_safe, pdf_of_document

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("009512DFP.xml", "<x/>")
        z.writestr("pequeno.pdf", b"%PDF-1.4 pequeno")
        z.writestr("155122_009512.pdf", b"%PDF-1.4 " + b"x" * 5000)
    # the largest PDF in the package
    assert pdf_of_document(buf.getvalue()).startswith(b"%PDF-1.4 xxx")
    assert pdf_of_document(b"%PDF-1.6 release") == b"%PDF-1.6 release"
    assert pdf_of_document(b"<html>") is None
    assert (
        link_safe("http://www.rad.cvm.gov.br/ENETCONSULTA/x")
        == "https://www.rad.cvm.gov.br/ENETCONSULTA/x"
    )


def test_rss_news() -> None:
    import asyncio

    import httpx

    from backend.internet.tools import news

    rss = """<rss><channel>
    <item><title>Selic fica em 10% - Valor</title><link>https://a/1</link>
      <pubDate>Wed, 28 Oct 2026 10:00:00 GMT</pubDate><source>Valor</source></item>
    <item><title>IFIX bate recorde - InfoMoney</title><link>https://a/2</link>
      <pubDate>Wed, 28 Oct 2026 12:00:00 GMT</pubDate><source>InfoMoney</source></item>
    <item><title>Selic fica em 10% - G1</title><link>https://a/3</link><source>G1</source></item>
    </channel></rss>"""

    async def rodar() -> dict:
        t = httpx.MockTransport(lambda r: httpx.Response(200, text=rss))
        async with httpx.AsyncClient(transport=t) as c:
            return await news(c, "fiis")

    d = asyncio.run(rodar())
    assert [n["titulo"] for n in d["noticias"]] == ["IFIX bate recorde", "Selic fica em 10%"]
    assert d["noticias"][0]["fonte"] == "InfoMoney"


def test_currencies_fall_back_to_yahoo_when_awesomeapi_refuses() -> None:
    import asyncio

    import httpx

    from backend.internet.tools import currencies

    def responder(r: httpx.Request) -> httpx.Response:
        if "awesomeapi" in r.url.host:
            return httpx.Response(429)  # a AwesomeAPI recusa o IP da VPS
        assert r.url.path.endswith("/USDBRL=X")
        meta = {"regularMarketPrice": 5.59, "chartPreviousClose": 5.5, "currency": "BRL"}
        return httpx.Response(200, json={"chart": {"result": [{"meta": meta}]}})

    async def rodar() -> dict:
        async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as c:
            return await currencies(c, ["USD-BRL"])

    d = asyncio.run(rodar())
    assert d["fonte"] == "Yahoo Finance" and d["cotacoes"]["USD-BRL"]["venda"] == 5.59


def test_all_statements_match_the_per_company_reading(pasta: Path) -> None:
    c = CVM(pasta)
    one = c.statements(9999)
    assert one
    assert c.all_statements(5)[9999] == one


def test_impact_map_local_first_and_claude_only_on_bad_answer(pasta: Path) -> None:
    import asyncio
    import json as js

    from finance import impact_map

    c = CVM(pasta)
    [company] = c.fetch("EMPX4")
    headlines = [
        {"titulo": "Governo muda imposto do setor", "url": "https://x/1", "fonte": "X"},
        {"titulo": "Cliente da empresa amplia contrato", "url": "https://x/2", "fonte": "Y"},
    ]
    good = {
        "resumo": "Depende do governo.",
        "nos": [
            {"nome": "Governo federal", "tipo": "governo", "impacto": "negativo", "forca": 3,
             "relacao": "Imposto", "fatos": [{"texto": "Imposto maior", "noticia": 1}]},
            {"nome": "Cliente", "ticker": "INVENTADO3", "tipo": "acao", "impacto": "positivo",
             "relacao": "Compra", "fatos": [{"texto": "Contrato", "noticia": 2}]},
            {"nome": "Dólar", "tipo": "externo", "relacao": "Exporta",
             "fatos": [{"texto": "Exporta", "noticia": 0}]},
        ],
    }
    bad = {"resumo": "", "nos": [{"nome": "X", "ticker": "NADA3", "relacao": "?"}]}
    calls: list[str] = []

    def fake(name: str, answer: dict) -> Any:
        async def llm(messages: list) -> str:
            calls.append(name)
            return js.dumps(answer)

        return llm

    local, claude = fake("local", good), fake("claude", bad)
    m = asyncio.run(impact_map.generate(local, c, company, "EMPX4", headlines, claude))
    assert calls == ["local"] and m["gerado_por"] == "local" and not m["problema"]
    client = next(n for n in m["nos"] if n["nome"] == "Cliente")
    assert client["ticker"] == ""  # made-up ticker dropped, the name stays
    assert m["nos"][0]["fatos"][0]["url"] == "https://x/1"
    assert m["nos"][2]["fatos"][0]["conferir"] is True

    calls.clear()
    local, claude = fake("local", bad), fake("claude", good)
    m = asyncio.run(impact_map.generate(local, c, company, "EMPX4", headlines, claude))
    assert calls == ["local", "claude"]
    assert m["gerado_por"] == "claude" and m["motivo_revisao"] == "poucas ligações"


def test_logo_converted_to_png_and_missing_remembered(tmp_path: Path) -> None:
    from finance import logos

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<rect width="10" height="10"/></svg>'
    )
    assert logos.stored(tmp_path, "PETR4") is None
    png = logos.save(tmp_path, "PETR4", svg)
    assert png.startswith(b"\x89PNG") and logos.stored(tmp_path, "petr4") == png
    assert logos.save(tmp_path, "NADA3", None) == b""
    assert logos.stored(tmp_path, "NADA3") == b""  # no new fetch for a week
