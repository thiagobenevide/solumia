"""Exportação do dataset (`docs/PLANO-DATASET.md` §4 e F6): registro → visões de treino e avaliação.

`exportacoes/<data>/`: `sft/<tarefa>.{train,val}.jsonl` (mensagens de chat; resposta = só o JSON do N1),
`dpo/<tarefa>.jsonl` (prompt, chosen, rejected), `eval/<tarefa>.jsonl` (casos do ouro), `esquemas/` (JSON Schema do
N1 de cada app, que vira gramática no llama.cpp) e `manifesto.json` (hash de cada arquivo, contagens e versões).
O prompt é montado aqui, do contexto estruturado, com o modelo de prompt da época da exportação. A montagem entra por
trecho de ~45 s (cabe no contexto do modelo local e multiplica os exemplos). A divisão é por grupo (sha1), nunca
por registro: variações e ajustes de uma peça ficam do mesmo lado. O ouro nunca entra no treino.
"""
import hashlib
import json
from datetime import datetime
from pathlib import Path

from esteira.dataset import registry as R

def _folders():  # seguem R.PASTA em tempo de execução (os testes a redirecionam)
    return R.FOLDER / "exportacoes", R.FOLDER / "ouro"

VALIDATION, FRACTION_GOLD, SPAN = 0.1, 0.08, 45.0
TASKS = ("peca_animar", "montar", "corrigir_montagem", "thumb_compor", "foto_tratar")

INSTRUCTIONS = {
    "peca_animar": "Escreva a peça de motion graphics desta ficha como documento N1 do EffectCraft.",
    "montar": "Monte este trecho do episódio no FilmCraft: responda com as operações N1 da montagem.",
    "corrigir_montagem": "Corrija a montagem: responda só com as operações N1 de correção.",
    "thumb_compor": "Componha a thumbnail do episódio no PhotoCraft como documento N1.",
    "foto_tratar": "Decida o tratamento desta foto (foco, recorte, separar planos); a receita do canal faz o resto.",
}


def schema(task: str):
    from esteira.n1 import effectcraft, filmcraft, photocraft
    return {"peca_animar": effectcraft.Piece, "montar": filmcraft.Assembly, "corrigir_montagem": filmcraft.Assembly,
            "thumb_compor": photocraft.Composition, "foto_tratar": photocraft.PhotoDecision}[task]


def _fraction(key: str) -> float:
    return int(hashlib.sha1(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def _context(r: dict) -> dict:
    c = r["contexto"]
    return R.read_artifact(c["ref"]) if set(c) == {"ref"} else c


def answer(r: dict):
    """A saída que o modelo aprende (N1 ou N2), sem os anexos do registro."""
    s = R.read_artifact(r["saida"]["n1"])
    if r["tarefa"] == "peca_animar":
        return s.get("peca_n1") or None
    return s


def context_model(r: dict) -> dict:
    """O que o modelo recebe (sem campos de controle)."""
    c = dict(_context(r))
    if r["tarefa"] == "peca_animar":
        s = R.read_artifact(r["saida"]["n1"])
        card = {k: v for k, v in (s.get("ficha") or {}).items()
                 if k not in ("estado", "versao", "origem", "notas", "id", "motor")}
        return {"ficha": card, "pedido": c.get("pedido"), "modo": c.get("modo"), "comentario": c.get("comentario")}
    if r["tarefa"] == "corrigir_montagem" and isinstance(c.get("montagem"), str):
        c["montagem"] = R.read_artifact(c["montagem"])
    return c


def prompt(task: str, context: dict, examples=()) -> str:
    parts = [INSTRUCTIONS[task], "Responda só com JSON válido no esquema. Nada de texto fora do JSON."]
    for k, (cx, rx) in enumerate(examples, 1):
        parts.append(f"<exemplo {k}>\n<contexto>{json.dumps(cx, ensure_ascii=False)}</contexto>\n"
                      f"<resposta>{json.dumps(rx, ensure_ascii=False)}</resposta>\n</exemplo {k}>")
    parts.append(f"<contexto>{json.dumps(context, ensure_ascii=False)}</contexto>")
    return "\n\n".join(parts)


def _system(task: str) -> str:
    # curto de propósito: o formato é garantido pela gramática do esquema na inferência; o JSON Schema inteiro
    # incharia cada exemplo e estouraria o contexto do treino (16 GB de VRAM)
    app = R.TASKS[task]
    return f"Você opera o {app} pela linguagem N1 v1 e responde só com o JSON do esquema da tarefa {task}."


# ---------- montagem por trecho ----------

def spans_assembly(ctx: dict, doc: dict) -> list[tuple[dict, dict]]:
    """Divide uma montagem em janelas de ~TRECHO s: (contexto do trecho, ops do trecho). As operações globais
    (sequência, narração, cor, música, legendas) ficam no primeiro trecho."""
    duration = ctx.get("duracao") or max((o.get("em", 0) + (o.get("dur") or 0) for o in doc["ops"]), default=0)
    if duration <= SPAN * 1.5:
        return [(ctx, doc)]
    windows, a = [], 0.0
    while a < duration:
        windows.append((a, min(duration, a + SPAN)))
        a += SPAN
    names_of = {}
    for o in doc["ops"]:
        if o["op"] in ("colocar", "texto"):
            k = next((i for i, (x, y) in enumerate(windows) if x <= o["em"] < y), len(windows) - 1)
            names_of[o["id"]] = k
    output = []
    for i, (x, y) in enumerate(windows):
        ops = [o for o in doc["ops"] if names_of.get(o.get("id") or o.get("alvo"), 0) == i]
        cx = {**{k: v for k, v in ctx.items() if k not in ("cenas", "graficos", "chaves")}, "trecho": [x, y],
              "cenas": [c for c in ctx.get("cenas", []) if x <= (c.get("inicio") or 0) < y],
              "graficos": [g for g in ctx.get("graficos", []) if x <= (g.get("inicio") or 0) < y],
              "chaves": [k for k in ctx.get("chaves", []) if x <= (k.get("inicio") or 0) < y]}
        output.append((cx, {"versao": 1, "ops": ops}))
    return output


# ---------- ouro ----------

def gold(task: str) -> set[str]:
    """Ids do ouro da tarefa. Sem arquivo, escolhe os grupos pelo sha1 (≈8%, ao menos 1 com 5+ grupos) e grava."""
    file = _folders()[1] / R.TASKS[task] / f"{task}.jsonl"
    if file.exists():
        return {json.loads(x)["id"] for x in file.read_text().splitlines() if x.strip()}
    good = [r for r in R.records(task) if r["uso"] == "sft"]
    groups = sorted({r["grupo"] for r in good}, key=lambda g: _fraction("ouro:" + g))
    if len(groups) < 5:
        return set()
    chosen = {g for g in groups if _fraction("ouro:" + g) < FRACTION_GOLD} or {groups[0]}
    ids = [r["id"] for r in good if r["grupo"] in chosen]
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("".join(json.dumps({"id": i, "auto": True}) + "\n" for i in ids))
    return set(ids)


def mark_gold(task: str, ids: list[str]) -> None:
    file = _folders()[1] / R.TASKS[task] / f"{task}.jsonl"
    current = gold(task) if file.exists() else set()
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file, "a") as f:
        for i in ids:
            if i not in current:
                f.write(json.dumps({"id": i, "auto": False}) + "\n")


# ---------- exportação ----------

def _pairs(task: str, usage: str = "sft") -> list[tuple[dict, dict]]:
    """(contexto, resposta) de cada registro bom; a montagem vira trechos."""
    out = []
    for r in R.records(task):
        if r["uso"] != usage:
            continue
        resp = answer(r)
        if resp is None:
            continue
        cx = context_model(r)
        if task == "montar":
            out += [(r, c, d) for c, d in spans_assembly(cx, resp)]
        else:
            out.append((r, cx, resp))
    return out


def cases_eval(task: str) -> list[dict]:
    ids = gold(task)
    cases = []
    for r, cx, resp in _pairs(task):
        if r["id"] in ids:
            cases.append({"id": r["id"], "tarefa": task, "contexto": cx, "referencia": resp})
    return cases


def _side(task: str, usage: str) -> str | None:
    """Pair side of a record. In execution-checked tasks a gate-verified version beats a failed one of the same
    piece (the execution reward of GRPO-style training, as a preference pair)."""
    if usage == "sft":
        return "bom"
    if usage == "dpo_ruim":
        return "ruim"
    if task == "thumb_compor" and usage == "pendente":
        return "ruim"
    if task in R.SILVER_TASKS and usage == "prata":
        return "bom"
    if task in R.SILVER_TASKS and usage == "descartar":
        return "ruim"
    return None


def _dpo(task: str) -> list[dict]:
    """Pares do mesmo grupo: bom × ruim. Nas thumbs, a escolhida × as outras candidatas do mesmo episódio."""
    by_choice: dict[str, dict[str, list]] = {}
    for r in R.records(task):
        side = _side(task, r["uso"])
        if side:
            by_choice.setdefault(r["grupo"], {"bom": [], "ruim": []})[side].append(r)
    output = []
    for g in by_choice.values():
        for b in g["bom"]:
            for m in g["ruim"]:
                rb, rm = answer(b), answer(m)
                if rb is None or rm is None or rb == rm:
                    continue
                output.append({"grupo": b["grupo"], "prompt": prompt(task, context_model(b)),
                              "chosen": json.dumps(rb, ensure_ascii=False), "rejected": json.dumps(rm, ensure_ascii=False)})
    return output


REPAIR_INSTRUCTION = ("A versão anterior abaixo foi reprovada pelo portão com estes erros. Corrija só o que "
                      "os erros apontam e responda com o documento N1 completo corrigido.")


def _repairs(task: str) -> list[dict]:
    """Repair examples (renderer-in-the-loop): failed version + gate errors → the child version that passed.
    The local model learns to fix its own mistakes, which is what most rounds of the factory ask of it."""
    records = list(R.records(task))
    by_id = {}
    for r in records:
        by_id[r["id"]] = r
    output = []
    for r in records:
        parent = by_id.get(r.get("pai") or "")
        if r["uso"] not in ("sft", "prata") or parent is None or parent["uso"] != "descartar":
            continue
        fixed, previous = answer(r), answer(parent)
        if fixed is None or previous is None or fixed == previous:
            continue
        errors = (parent.get("portao") or {}).get("erros") or []
        user = (f"{prompt(task, context_model(r))}\n\n{REPAIR_INSTRUCTION}\n"
                f"<versao_anterior>{json.dumps(previous, ensure_ascii=False)}</versao_anterior>\n"
                f"<erros>{json.dumps(errors, ensure_ascii=False)}</erros>")
        output.append({"id": r["id"], "tarefa": task, "grupo": r["grupo"], "messages": [
            {"role": "system", "content": _system(task)}, {"role": "user", "content": user},
            {"role": "assistant", "content": json.dumps(fixed, ensure_ascii=False)}]})
    return output


def _silver(task: str) -> list[dict]:
    if task not in R.SILVER_TASKS:
        return []
    lines = []
    for r, cx, resp in _pairs(task, "prata"):
        lines.append({"id": r["id"], "tarefa": task, "grupo": r["grupo"], "messages": [
            {"role": "system", "content": _system(task)}, {"role": "user", "content": prompt(task, cx)},
            {"role": "assistant", "content": json.dumps(resp, ensure_ascii=False)}]})
    return lines


def export(tasks=None) -> dict:
    from esteira.n1 import save_schemas
    destination = _folders()[0] / datetime.now().strftime("%Y%m%d-%H%M%S")
    summary = {"em": datetime.now().isoformat(timespec="seconds"), "pasta": str(destination), "tarefas": {}}
    files = save_schemas(destination / "esquemas")
    for t in tasks or TASKS:
        ids_gold = gold(t)
        sft = {"train": [], "val": []}
        evaluation = []
        for r, cx, resp in _pairs(t):
            if r["id"] in ids_gold:
                evaluation.append({"id": r["id"], "contexto": cx, "referencia": resp})
                continue
            line = {"id": r["id"], "tarefa": t, "grupo": r["grupo"], "messages": [
                {"role": "system", "content": _system(t)},
                {"role": "user", "content": prompt(t, cx)},
                {"role": "assistant", "content": json.dumps(resp, ensure_ascii=False)}]}
            sft["val" if _fraction(r["grupo"]) < VALIDATION else "train"].append(line)
        dpo = _dpo(t)
        silver, repairs = _silver(t), _repairs(t)
        for name, lines in (("sft/" + t + ".train.jsonl", sft["train"]), ("sft/" + t + ".val.jsonl", sft["val"]),
                             ("dpo/" + t + ".jsonl", dpo), ("eval/" + t + ".jsonl", evaluation),
                             ("prata/" + t + ".jsonl", silver), ("reparo/" + t + ".jsonl", repairs)):
            file = destination / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))
            files.append(file)
        summary["tarefas"][t] = {"sft": len(sft["train"]), "val": len(sft["val"]), "dpo": len(dpo),
                                "eval": len(evaluation), "prata": len(silver), "reparo": len(repairs)}
    summary["manifesto"] = {str(a.relative_to(destination)): hashlib.sha256(a.read_bytes()).hexdigest() for a in files}
    (destination / "manifesto.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    return summary


def last() -> Path | None:
    base = _folders()[0]
    folders = sorted(base.glob("*/manifesto.json")) if base.exists() else []
    return folders[-1].parent if folders else None


def hash_export(folder: Path) -> str:
    return hashlib.sha256((Path(folder) / "manifesto.json").read_bytes()).hexdigest()[:16]
