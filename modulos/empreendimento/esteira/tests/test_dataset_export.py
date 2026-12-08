"""Exportação: trechos da montagem, divisão por grupo, ouro fora do treino e pares DPO."""
import json

from esteira import bench
from esteira.dataset import export as X
from esteira.dataset import registry as R


def _assembly(duration=120):
    ops = [{"op": "sequencia", "nome": "e"}, {"op": "colocar", "id": "narracao", "midia": "narracao",
                                               "trilha": "narracao", "em": 0}]
    for k in range(0, int(duration), 10):
        ops += [{"op": "colocar", "id": f"c{k}", "midia": f"cena:{k}", "trilha": "base", "em": k, "dur": 10},
                {"op": "ken_burns", "alvo": f"c{k}", "movimento": "zoom_in", "zoom": 8}]
    return {"versao": 1, "ops": ops}


def test_assembly_segments_cover_everything_without_repeating():
    doc = _assembly()
    ctx = {"duracao": 120, "cenas": [{"id": k, "inicio": k} for k in range(0, 120, 10)], "graficos": [], "chaves": []}
    parts = X.spans_assembly(ctx, doc)
    assert len(parts) == 3 and parts[0][0]["trecho"] == [0.0, 45.0]
    everything = [json.dumps(o, sort_keys=True) for _, d in parts for o in d["ops"]]
    assert sorted(everything) == sorted(json.dumps(o, sort_keys=True) for o in doc["ops"])
    assert parts[0][1]["ops"][0]["op"] == "sequencia" and all(c["inicio"] >= 45 for c in parts[1][0]["cenas"])


def test_export_splits_by_group_removes_gold_and_builds_dpo():
    for g in range(12):
        for v in ("escolhida", None):
            rg = R.write("foto_tratar", group=f"foto:{g}", context={"g": g}, origin="t",
                          output={"foco": [0.5, 0.5], "recortar": v is None, "separar_planos": False})
            if v:
                R.evaluate(rg, v)
            else:
                R.evaluate(rg, "reprovada", motivo="recorte desnecessário")
    r = X.export(["foto_tratar"])
    t = r["tarefas"]["foto_tratar"]
    assert t["sft"] + t["val"] + t["eval"] == 12 and t["eval"] >= 1 and t["dpo"] == 12
    folder = X.last()
    line = json.loads((folder / "sft/foto_tratar.train.jsonl").read_text().splitlines()[0])
    assert [m["role"] for m in line["messages"]] == ["system", "user", "assistant"]
    assert json.loads(line["messages"][2]["content"])["recortar"] is False
    assert "manifesto" in json.loads((folder / "manifesto.json").read_text())
    cases = bench.cases("n1_foto_tratar")
    assert cases and bench.score_n1("foto_tratar", cases[0],
                                     X.schema("foto_tratar").model_validate(cases[0]["referencia"])) == 1.0


def test_gate_verified_piece_is_silver_and_feeds_repair_and_dpo():
    piece = {"peca_n1": {"elementos": [{"tipo": "texto", "nome": "T", "conteudo": "{{titulo}}"}]}, "ficha": {}}
    fixed = {"peca_n1": {"elementos": [{"tipo": "texto", "nome": "T", "conteudo": "{{valor}}"}]}, "ficha": {}}
    bad = R.write("peca_animar", group="peca:p", context={"modo": "nova"}, output=piece, origin="local:t",
                  gate={"ok": False, "erros": ["marcador literal"]})
    good = R.write("peca_animar", group="peca:p", context={"modo": "nova"}, output=fixed, origin="local:t",
                   parent=bad, gate={"ok": True, "erros": []})
    uses = {r["id"]: r["uso"] for r in R.records("peca_animar")}
    assert uses == {bad: "descartar", good: "prata"}
    repairs = X._repairs("peca_animar")
    assert [x["id"] for x in repairs] == [good]
    assert "marcador literal" in repairs[0]["messages"][1]["content"]
    assert len(X._silver("peca_animar")) == 1
    assert len(X._dpo("peca_animar")) == 1
    R.evaluate(good, "aprovada")
    assert {r["id"]: r["uso"] for r in R.records("peca_animar")}[good] == "sft"


def test_relation_errors_from_measured_overlaps_and_placeholders():
    from esteira.studio import ec
    out = "sobrepoe Titulo | Valor\nmarcador Rotulo\nok 4 camadas\n"
    errors = ec.relation_errors(out, "clara 16:9")
    assert len(errors) == 2 and "Titulo | Valor" in errors[0] and "Rotulo" in errors[1]
    assert ec.relation_errors("ok 4 camadas\n", "clara 16:9") == []
