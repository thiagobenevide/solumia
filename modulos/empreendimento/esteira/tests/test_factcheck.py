import json

import pymupdf
from esteira import factcheck
from esteira.factcheck import Claim, Claims, Verdict

PDF_TEXT = (
    "Households that received the cash transfer increased savings by 12.5% after one year. "
    "The effect was measured in rural Kenya between 2015 and 2017. "
    "No effect was found on long-term debt."
)

SCRIPT = """---
video: 1
status: rascunho
---

# Roteiro — 001 Teste

## Parte 1 — Gancho (0:00)

**Passo 1**
"Famílias que receberam a transferência pouparam 12,5% a mais em um ano."
> [!cite] Smith et al. (2019) — Journal
> **Título:** Cash and savings
> **PDF:** [[Referências/Artigos/cash.pdf#page=1|cash]]
> **Página:** 1
> **EN:** ==Households that received the cash transfer increased savings by 12.5% after one year.==
> **PT:** Famílias pouparam 12,5% a mais.

**Passo 2**
"Isso acaba com as dívidas de qualquer família."

**Passo 3**
"Dinheiro na mão muda tudo."
"""


def make_vault(tmp_path):
    articles = tmp_path / "vault" / "Referências" / "Artigos"
    articles.mkdir(parents=True)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(40, 40, 560, 800), PDF_TEXT, fontsize=10)
    doc.save(articles / "cash.pdf")
    script = tmp_path / "script.md"
    script.write_text(SCRIPT)
    return script, {"vault": str(tmp_path / "vault"), "artigos": str(articles)}


def fake_ask(text, schema, **_kwargs):
    if schema is Claims:
        line = text.split("Line to split:", 1)[1]
        if "pouparam 12,5%" in line:
            return Claims(claims=[Claim(texto="Famílias pouparam 12,5% a mais em um ano",
                                        en="Families got the transfer and saved 12.5% more",
                                        kind="fact")])
        if "dívidas" in line:
            return Claims(claims=[Claim(texto="A transferência acaba com as dívidas",
                                        en="The transfer eliminates the debts of any family",
                                        kind="fact")])
        return Claims(claims=[Claim(texto="Dinheiro na mão muda tudo",
                                    en="Cash changes everything",
                                    kind="opinion")])
    if "saved 12.5%" in text:
        return Verdict(label="supported", reason="same number",
                       evidence=PDF_TEXT.split(". ")[0] + ".")
    if "debts" in text:
        return Verdict(label="refuted", reason="no effect on debt",
                       evidence="No effect was found on long-term debt.")
    return Verdict(label="not_enough_info", evidence="", reason="")


def test_numbers_ignore_years_and_single_digits():
    assert factcheck.numbers_of("Em 2019, 3 grupos pouparam 12,5% e 40 mil") == {"125", "40"}


def test_opinion_marker():
    assert factcheck.has_opinion_marker("Na minha leitura, isso muda tudo.")
    assert not factcheck.has_opinion_marker("Isso muda tudo.")


def test_evidence_must_be_in_chunk():
    chunk = "Households that received the cash transfer increased savings by 12.5% after one year."
    assert factcheck.evidence_in_chunk("increased savings by 12.5% after one year", chunk)
    assert not factcheck.evidence_in_chunk("savings doubled among urban workers in Brazil", chunk)


def test_chunks_respect_size(tmp_path):
    _script, cfg = make_vault(tmp_path)
    chunks = factcheck.chunk_pdf(factcheck.resolve_pdf("Referências/Artigos/cash.pdf", cfg))
    assert len(chunks) == 1 and chunks[0]["page"] == 1 and "12.5%" in chunks[0]["text"]


def test_run_flags_refuted_and_unmarked_opinion(tmp_path, monkeypatch):
    script, cfg = make_vault(tmp_path)
    monkeypatch.setattr(factcheck, "_sources_config", lambda: cfg)
    monkeypatch.setattr(factcheck, "OUTPUT", tmp_path / "out")
    monkeypatch.setattr(factcheck.local, "ask", fake_ask)
    report = factcheck.run(script)
    first, second, third = report["lines"]
    assert first["claims"][0]["label"] == "supported" and first["issues"] == []
    assert second["claims"][0]["label"] == "refuted"
    assert third["issues"][0]["kind"] == "unmarked_opinion"
    assert report["blocking"] == 1
    saved = json.loads((tmp_path / "out" / "script.json").read_text())
    assert saved["summary"]["refuted"] == 1
    assert "refuted" in (tmp_path / "out" / "script.md").read_text()


def test_annotate_is_idempotent(tmp_path, monkeypatch):
    script, cfg = make_vault(tmp_path)
    monkeypatch.setattr(factcheck, "_sources_config", lambda: cfg)
    monkeypatch.setattr(factcheck, "OUTPUT", tmp_path / "out")
    monkeypatch.setattr(factcheck.local, "ask", fake_ask)
    report = factcheck.run(script)
    factcheck.annotate(script, report)
    factcheck.annotate(script, report)
    text = script.read_text()
    assert text.count(factcheck.ANNOTATION) == 2
    after_debt = text.split("dívidas de qualquer família.\"", 1)[1]
    assert after_debt.lstrip("\n").startswith(factcheck.ANNOTATION)
    assert "[!cite]" in text


def test_chunks_stop_at_references(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    body = "Savings rose by 12.5%. This is the main result.\nReferences\nLusardi A. 2010."
    page.insert_textbox(pymupdf.Rect(40, 40, 560, 800), body, fontsize=10)
    doc.save(tmp_path / "r.pdf")
    chunks = factcheck.chunk_pdf(tmp_path / "r.pdf")
    joined = " ".join(chunk["text"] for chunk in chunks)
    assert "main result" in joined and "Lusardi" not in joined


def test_import_warns_about_fact_check(tmp_path, monkeypatch, capsys):
    from esteira.sources import importer

    monkeypatch.setattr(factcheck, "OUTPUT", tmp_path)
    script = tmp_path / "Roteiro.md"
    importer._warn_fact_check(script)
    assert "not fact-checked" in capsys.readouterr().out
    (tmp_path / "Roteiro.json").write_text(json.dumps({"blocking": 3}))
    importer._warn_fact_check(script)
    assert "3 claim(s)" in capsys.readouterr().out


def test_gold_export_and_score(tmp_path, monkeypatch):
    monkeypatch.setattr(factcheck, "OUTPUT", tmp_path)
    monkeypatch.setattr(factcheck, "GOLD", tmp_path / "gold.md")
    report = {"lines": [{"claims": [
        {"kind": "fact", "label": "supported", "texto": "a", "source": {"label": "X (2020)"}},
        {"kind": "fact", "label": "refuted", "texto": "b", "evidence": "e"},
        {"kind": "opinion", "texto": "c"}]}]}
    (tmp_path / "r.json").write_text(json.dumps(report))
    assert factcheck.gold_export() == 2
    text = (tmp_path / "gold.md").read_text().replace("- [ ] **supported**", "- [x] **supported**")
    (tmp_path / "gold.md").write_text(text)
    scores = factcheck.gold_score()
    assert scores["supported"]["accuracy"] == 1.0 and scores["refuted"]["accuracy"] == 0.0
