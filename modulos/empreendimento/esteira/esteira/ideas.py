"""Local idea engine (Phase 5 of docs/research/ROADMAP.md): video ideas from the demand map,
no Claude.

`./dark ideas <audience report (slug or .json)> --channel finlumia [--top 20]`
1. Overgenerate from real pains: N ideas per demand cluster (*Can LLMs Generate Novel Research
   Ideas?*: generate many, deduplicate, rank).
2. Deduplicate with EmbeddingGemma, also against titles already in the channel plan and scripts.
3. Feasibility: number of open-access studies for each idea's academic query (OpenAlex); LLM ideas
   tend to be novel but less feasible, so evidence is measured, not assumed.
4. Absolute rubric score by the local judge, feedback before scores (Prometheus 2).
5. Swiss-style pairwise rounds among the best; each pair judged in both orders and only a consistent
   win counts (*Judging LLM-as-a-Judge*: position bias).
Output: `cache/ideas/<channel>-<date>.json/.md` and a note in the vault `<channel>/Ideias/`.
"""

import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

import requests
from pydantic import BaseModel, Field

from esteira import factcheck, scriptwriter
from esteira.ai import embeddings, local
from esteira.audience import OUTPUT as AUDIENCE
from esteira.core import trace
from esteira.project import CACHE

OUTPUT = CACHE / "ideas"
PER_CLUSTER = 6
CLUSTERS = 15
DUPLICATE = 0.88
SHORTLIST = 24
ROUNDS = 4
WEIGHTS = {"value": 0.3, "hook": 0.15, "evidence": 0.25, "fit": 0.15, "novelty": 0.15}


class Idea(BaseModel):
    title: str = Field(max_length=120)
    hook: str = Field(max_length=300)
    promise: str = Field(max_length=300)
    search: str = Field(max_length=120)
    format: Literal["M", "L", "S"] = "M"


class Ideas(BaseModel):
    ideas: list[Idea] = Field(min_length=1, max_length=10)


class Judgement(BaseModel):
    feedback: str = Field(max_length=800)
    value: int = Field(ge=1, le=5)
    hook: int = Field(ge=1, le=5)
    evidence: int = Field(ge=1, le=5)
    fit: int = Field(ge=1, le=5)
    novelty: int = Field(ge=1, le=5)


class Pair(BaseModel):
    reason: str = Field(max_length=500)
    winner: Literal["A", "B"]


# ---------------------------------------------------------------- inputs


def load_audience(name):
    path = Path(name)
    if not path.exists():
        path = AUDIENCE / (name.removesuffix(".json") + ".json")
    if not path.exists():
        raise SystemExit(f"audience report not found: {name} (run ./dark audience first)")
    return json.loads(path.read_text())


def channel_folder(channel):
    return scriptwriter._vault() / "Notas/Empreendimento/YouTube" / channel


def channel_brief(channel):
    for note in sorted(channel_folder(channel).glob("Canal *.md")):
        text = re.sub(r"^---.*?---\s*", "", note.read_text(), flags=re.S)
        return text[:1800]
    return channel


def existing_titles(channel):
    titles = []
    folder = channel_folder(channel)
    for script in sorted((folder / "Roteiros").glob("Roteiro — *.md")):
        titles.append(re.sub(r"^Roteiro — \d+\w? ", "", script.stem))
    for arc in sorted((folder / "Temas").rglob("*Arco*.md")):
        for line in arc.read_text().splitlines():
            if re.match(r"^\|\s*\d+\s*\|", line):
                cells = line.strip().strip("|").split("|")
                if len(cells) > 2:
                    titles.append(re.sub(r"\s*·\s*\[\[.*$", "", cells[2]).strip("* "))
    return titles


# ---------------------------------------------------------------- 1. generate


def generate_for(cluster, brief):
    examples = []
    for example in cluster.get("examples", [])[:4]:
        examples.append(example["text"][:160].replace("\n", " "))
    text = local.prompt(
        "ideas_generate",
        canal=brief,
        label=cluster["label"],
        pergunta=cluster["question"],
        dor=cluster["pain"],
        exemplos=" | ".join(examples),
        n=PER_CLUSTER,
    )
    answer = local.ask(text, Ideas, temperature=0.8, max_tokens=2500, operation="ideas")
    rows = []
    if answer is None:
        return rows
    for idea in answer.ideas:
        rows.append(
            {
                **idea.model_dump(),
                "cluster": cluster["label"],
                "pain": cluster["pain"],
                "opportunity": cluster.get("opportunity", 0),
            }
        )
    return rows


# ---------------------------------------------------------------- 2. deduplicate


def embed(texts):
    if not texts or not embeddings.available():
        return None
    return embeddings.vectors(texts, prefix=embeddings.DOCUMENT)


def is_duplicate(index, vectors, kept, ideas):
    for other in kept:
        if vectors and embeddings.cosine(vectors[index], vectors[other]) >= DUPLICATE:
            return True
        if not vectors and factcheck.similar_text(
            ideas[index]["title"], ideas[other]["title"], 0.6
        ):
            return True
    return False


def is_existing(index, vectors, existing_vectors, existing, ideas):
    if vectors and existing_vectors:
        for vector in existing_vectors:
            if embeddings.cosine(vectors[index], vector) >= DUPLICATE:
                return True
        return False
    title = ideas[index]["title"]
    return any(factcheck.similar_text(title, other, 0.6) for other in existing)


def deduplicate(ideas, existing):
    texts = []
    for idea in ideas:
        texts.append(idea["title"] + ". " + idea["promise"])
    vectors = embed(texts)
    existing_vectors = embed(existing)
    order = sorted(range(len(ideas)), key=lambda index: -ideas[index]["opportunity"])
    kept = []
    for index in order:
        if is_existing(index, vectors, existing_vectors, existing, ideas):
            continue
        if not is_duplicate(index, vectors, kept, ideas):
            kept.append(index)
    result = []
    for index in kept:
        result.append(ideas[index])
    return result


# ---------------------------------------------------------------- 3. feasibility


def open_studies(search):
    # title/abstract only: full-text search counts almost everything and stops discriminating
    params = {"filter": "is_oa:true,title_and_abstract.search:" + search, "per_page": 1}
    key = scriptwriter._key_openalex()
    if key:
        params["api_key"] = key
    try:
        response = requests.get(
            "https://api.openalex.org/works", params=params, headers=scriptwriter.UA, timeout=30
        )
        return int(response.json().get("meta", {}).get("count", 0))
    except (requests.RequestException, ValueError):
        return 0


# ---------------------------------------------------------------- 4. rubric


def judge(idea, brief):
    text = local.prompt(
        "ideas_judge",
        canal=brief,
        titulo=idea["title"],
        gancho=idea["hook"],
        promessa=idea["promise"],
        dor=idea["pain"],
        estudos=idea["studies"],
    )
    return local.ask(text, Judgement, max_tokens=900, operation="ideas")


def rubric_score(judgement):
    total = 0.0
    for name, weight in WEIGHTS.items():
        total += weight * getattr(judgement, name)
    return round(total, 2)


# ---------------------------------------------------------------- 5. pairwise


def describe(idea):
    return idea["title"] + " — " + idea["hook"] + " Promise: " + idea["promise"]


def prefers(first, second, brief):
    text = local.prompt("ideas_pair", canal=brief, a=describe(first), b=describe(second))
    answer = local.ask(text, Pair, max_tokens=500, operation="ideas")
    if answer is None:
        return None
    return answer.winner


def consistent_winner(first, second, brief):
    """0 or 1 when both orders agree, None when the judge contradicts itself."""
    forward = prefers(first, second, brief)
    backward = prefers(second, first, brief)
    if forward == "A" and backward == "B":
        return 0
    if forward == "B" and backward == "A":
        return 1
    return None


def swiss_rounds(shortlist, brief, rounds=ROUNDS):
    for idea in shortlist:
        idea["wins"] = 0.0
    for number in range(rounds):
        trace.step("ideas", f"pairwise round {number + 1}/{rounds}")
        ordered = sorted(shortlist, key=lambda idea: (-idea["wins"], -idea["score"]))
        for start in range(0, len(ordered) - 1, 2):
            first = ordered[start]
            second = ordered[start + 1]
            winner = consistent_winner(first, second, brief)
            if winner is None:
                first["wins"] += 0.5
                second["wins"] += 0.5
            elif winner == 0:
                first["wins"] += 1
            else:
                second["wins"] += 1
    shortlist.sort(key=lambda idea: (-idea["wins"], -idea["score"]))
    return shortlist


# ---------------------------------------------------------------- report


def markdown(report):
    out = [
        "# Ideias — " + report["channel"] + " (" + report["created"][:10] + ")",
        "",
        "Do mapa de demanda: "
        + report["audience"]
        + " · "
        + str(report["generated"])
        + " geradas, "
        + str(report["unique"])
        + " únicas, sem Claude.",
        "",
        "| # | Título | Dor que responde | Estudos abertos | Nota | Vitórias |",
        "|---|---|---|---|---|---|",
    ]
    for number, idea in enumerate(report["ideas"], 1):
        cells = [
            str(number),
            idea["title"],
            idea["cluster"],
            str(idea["studies"]),
            str(idea["score"]),
            str(idea.get("wins", "")),
        ]
        out.append("| " + " | ".join(cells) + " |")
    out.append("")
    for number, idea in enumerate(report["ideas"], 1):
        out += [
            "## " + str(number) + ". " + idea["title"],
            "",
            "- Gancho: " + idea["hook"],
            "- Promessa: " + idea["promise"],
            "- Formato: " + idea["format"] + " · busca: `" + idea["search"] + "`",
            "- Avaliação: " + idea["feedback"],
            "",
        ]
    return "\n".join(out)


def save(report):
    name = report["channel"] + "-" + report["created"][:10]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / (name + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1))
    text = markdown(report)
    (OUTPUT / (name + ".md")).write_text(text)
    folder = channel_folder(report["channel"]) / "Ideias"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ("Ideias — " + report["created"][:10] + ".md")).write_text(text)
    return folder


def run(audience_name, channel, top=20):
    demand = load_audience(audience_name)
    brief = channel_brief(channel)
    clusters = demand["clusters"][:CLUSTERS]
    ideas = []
    for number, cluster in enumerate(clusters, 1):
        trace.step("ideas", f"generate {number}/{len(clusters)}: {cluster['label']}")
        ideas += generate_for(cluster, brief)
    unique = deduplicate(ideas, existing_titles(channel))
    print(f"  {len(ideas)} ideas, {len(unique)} unique and new")
    for number, idea in enumerate(unique, 1):
        trace.step("ideas", f"judge {number}/{len(unique)}")
        idea["studies"] = open_studies(idea["search"])
        judgement = judge(idea, brief)
        idea["feedback"] = judgement.feedback if judgement else ""
        idea["rubric"] = judgement.model_dump(exclude={"feedback"}) if judgement else {}
        base = rubric_score(judgement) if judgement else 0.0
        idea["score"] = round(base + 0.2 * math.log10(1 + idea["studies"]), 2)
    unique.sort(key=lambda idea: -idea["score"])
    shortlist = swiss_rounds(unique[:SHORTLIST], brief)
    report = {
        "channel": channel,
        "audience": demand["niche"],
        "created": datetime.now().isoformat(timespec="seconds"),
        "generated": len(ideas),
        "unique": len(unique),
        "ideas": shortlist[:top],
    }
    folder = save(report)
    print(f"  top {len(report['ideas'])} → {folder}")
    return report
