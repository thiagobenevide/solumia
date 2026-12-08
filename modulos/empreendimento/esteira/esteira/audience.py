"""Demand map of a niche: what people search for and complain about (Phase 4 of
docs/research/ROADMAP.md), local LLM only, no API keys.

`./dark audience "<seed>[,<seed>...]" [--niche TEXT] [--channel finlumia]`
1. Collect: YouTube and Google search suggestions for each seed, expanded with letters and question
   words (real queries, ranked by the engine); the top YouTube results (title, views) and the top
   comments of the most viewed ones (`yt-dlp`).
2. Facets per item with the local LLM: underlying question, pain, intent (Clio: extract facets
   first, then cluster; intent taxonomy as in *Using LLMs to Generate, Validate, and Apply User
   Intent Taxonomies*).
3. Cluster the questions with EmbeddingGemma (greedy, cosine threshold) and name each cluster
   with the LLM (TnT-LLM: the LLM writes the taxonomy, cheap steps apply it).
4. Score (heuristic, every column kept in the report so it can be judged):
   demand = weighted count of queries/comments in the cluster (higher suggestion rank weighs more);
   interest = median views of the top results for the cluster question;
   coverage = top results whose title already matches the cluster label;
   opportunity = demand × log10(1 + interest) / (1 + coverage).
Report: `cache/audience/<slug>.json` and `.md`; with `--channel`, also a note in the vault at
`Notas/Empreendimento/YouTube/<channel>/Audiência/`.
"""

import json
import math
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Literal

import requests
from pydantic import BaseModel, Field

from esteira import factcheck, scriptwriter
from esteira.ai import embeddings, local
from esteira.core import trace
from esteira.project import CACHE

OUTPUT = CACHE / "audience"
SUGGEST = "https://suggestqueries.google.com/complete/search"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) audience-research/1.0"}
LETTERS = "abcdefghijklmnopqrstuvwxyz"
QUESTION_WORDS = [
    "como",
    "por que",
    "o que é",
    "vale a pena",
    "quanto",
    "qual",
    "quando",
    "é melhor",
]
FACET_BATCH = 25
CLUSTER_SIMILARITY = 0.86
SAME_PAIN = 0.86
COVERED = 0.72
LABELED_CLUSTERS = 30
SCORED_CLUSTERS = 15
SEARCH_RESULTS = 10
COMMENT_VIDEOS = 3
COMMENTS_PER_VIDEO = 40
YT_DLP = str(Path(sys.executable).parent / "yt-dlp")


class Facet(BaseModel):
    id: int
    relevant: bool
    question: str = Field(default="", max_length=300)
    pain: str = Field(default="", max_length=300)
    intent: Literal["learn", "decide", "fix", "compare", "news", "other"] = "other"


class Facets(BaseModel):
    items: list[Facet]


class Label(BaseModel):
    label: str = Field(max_length=120)
    question: str = Field(max_length=300)
    pain: str = Field(max_length=300)
    angle: str = Field(max_length=300)


# ---------------------------------------------------------------- 1. collect


def suggestions(query, youtube):
    params = {"client": "firefox", "hl": "pt", "gl": "BR", "q": query}
    if youtube:
        params["ds"] = "yt"
    try:
        response = requests.get(SUGGEST, params=params, headers=HEADERS, timeout=15)
        return response.json()[1]
    except (requests.RequestException, ValueError, IndexError):
        return []


def expansions(seed):
    queries = [seed]
    for letter in LETTERS:
        queries.append(seed + " " + letter)
    for word in QUESTION_WORDS:
        queries.append(word + " " + seed)
    return queries


def collect_queries(seed):
    """{query: best rank weight} from YouTube and Google suggestions."""
    found = {}
    for youtube in (True, False):
        for query in expansions(seed):
            for rank, suggestion in enumerate(suggestions(query, youtube)):
                weight = 1 + (10 - min(rank, 10)) / 10
                if weight > found.get(suggestion, 0):
                    found[suggestion] = weight
            time.sleep(0.15)
    return found


def yt_dlp_json(args, timeout=300):
    result = subprocess.run([YT_DLP, *args], capture_output=True, text=True, timeout=timeout)
    rows = []
    for line in result.stdout.splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def search_videos(query, limit=SEARCH_RESULTS):
    videos = []
    for row in yt_dlp_json(["--flat-playlist", "-j", f"ytsearch{limit}:{query}"]):
        videos.append(
            {
                "id": row.get("id"),
                "title": row.get("title") or "",
                "views": row.get("view_count") or 0,
                "channel": row.get("channel") or "",
            }
        )
    return videos


def top_comments(video_id):
    args = [
        "--skip-download",
        "--write-comments",
        "-j",
        "--extractor-args",
        f"youtube:max_comments={COMMENTS_PER_VIDEO},all,0,0;comment_sort=top",
        "https://www.youtube.com/watch?v=" + video_id,
    ]
    comments = []
    for row in yt_dlp_json(args):
        for comment in row.get("comments") or []:
            text = (comment.get("text") or "").strip()
            if 15 <= len(text) <= 600:
                comments.append({"text": text, "likes": comment.get("like_count") or 0})
    return comments


def collect(seeds):
    items = []
    videos = {}
    for seed in seeds:
        trace.step("audience", f"suggestions: {seed}")
        for query, weight in collect_queries(seed).items():
            items.append({"kind": "query", "text": query, "weight": weight, "seed": seed})
        trace.step("audience", f"videos: {seed}")
        found = search_videos(seed)
        videos[seed] = found
        ranked = sorted(found, key=lambda video: -video["views"])
        for video in ranked[:COMMENT_VIDEOS]:
            trace.step("audience", f"comments: {video['title'][:60]}")
            for comment in top_comments(video["id"]):
                weight = 0.5 + min(1.0, math.log10(1 + comment["likes"]) / 3)
                items.append(
                    {"kind": "comment", "text": comment["text"], "weight": weight, "seed": seed}
                )
    return items, videos


# ---------------------------------------------------------------- 2. facets


def facet_batch(batch, niche):
    lines = []
    for number, item in enumerate(batch):
        lines.append(str(number) + ". (" + item["kind"] + ") " + item["text"][:400])
    text = local.prompt("audience_facets", nicho=niche, itens="\n".join(lines))
    answer = local.ask(text, Facets, max_tokens=4000, operation="audience")
    if answer is None:
        return
    for facet in answer.items:
        if 0 <= facet.id < len(batch) and facet.relevant and facet.question:
            batch[facet.id].update(question=facet.question, pain=facet.pain, intent=facet.intent)


def add_facets(items, niche):
    for start in range(0, len(items), FACET_BATCH):
        trace.step("audience", f"facets {start + 1}/{len(items)}")
        facet_batch(items[start : start + FACET_BATCH], niche)
    kept = []
    for item in items:
        if item.get("question"):
            kept.append(item)
    return kept


# ---------------------------------------------------------------- 3. clusters


def similarity(item_a, item_b, vector_a, vector_b):
    if vector_a is not None and vector_b is not None:
        return embeddings.cosine(vector_a, vector_b)
    if factcheck.similar_text(item_a["question"], item_b["question"], 0.5):
        return 1.0
    return 0.0


def cluster(items):
    """Greedy clustering: heaviest items first; each joins the closest cluster above threshold."""
    texts = []
    for item in items:
        texts.append(item["question"])
    vectors = (
        embeddings.vectors(texts, prefix=embeddings.DOCUMENT) if embeddings.available() else None
    )
    order = sorted(range(len(items)), key=lambda index: -items[index]["weight"])
    clusters = []
    for index in order:
        vector = vectors[index] if vectors else None
        best = None
        best_score = CLUSTER_SIMILARITY
        for group in clusters:
            score = similarity(items[index], items[group["head"]], vector, group["vector"])
            if score >= best_score:
                best = group
                best_score = score
        if best is None:
            clusters.append({"head": index, "vector": vector, "members": [index]})
        else:
            best["members"].append(index)
    return clusters


def demand_of(group, items):
    total = 0.0
    for index in group["members"]:
        total += items[index]["weight"]
    return round(total, 2)


def label_cluster(group, items, niche):
    lines = []
    for index in group["members"][:25]:
        item = items[index]
        lines.append("- " + item["question"] + (" | dor: " + item["pain"] if item["pain"] else ""))
    text = local.prompt("audience_label", nicho=niche, membros="\n".join(lines))
    return local.ask(text, Label, max_tokens=600, operation="audience")


# ---------------------------------------------------------------- 4. score


def coverage(question, videos):
    """Top results that already answer the question (embeddings; word overlap as fallback)."""
    titles = []
    for video in videos:
        titles.append(video["title"])
    vectors = embeddings.vectors([question] + titles) if titles and embeddings.available() else None
    count = 0
    for number, video in enumerate(videos):
        if vectors:
            if embeddings.cosine(vectors[0], vectors[number + 1]) >= COVERED:
                count += 1
        elif factcheck.similar_text(question, video["title"], 0.3):
            count += 1
    return count


def median(values):
    ordered = sorted(values)
    if not ordered:
        return 0
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def score(row):
    return round(row["demand"] * math.log10(1 + row["interest"]) / (1 + row["coverage"]), 2)


def labeled_row(group, items, niche):
    label = label_cluster(group, items, niche)
    if label is None:
        return None
    examples = []
    for index in group["members"][:6]:
        examples.append({"kind": items[index]["kind"], "text": items[index]["text"]})
    return {
        **label.model_dump(),
        "demand": demand_of(group, items),
        "size": len(group["members"]),
        "examples": examples,
        "interest": 0,
        "coverage": 0,
        "opportunity": 0.0,
    }


def merge_duplicates(rows):
    """Clusters the LLM named as the same pain become one (demand and size add up)."""
    questions = []
    for row in rows:
        questions.append(row["label"] + ". " + row["question"])
    vectors = embeddings.vectors(questions) if questions and embeddings.available() else None
    merged = []
    heads = []
    for number, row in enumerate(rows):
        target = None
        for position, head in enumerate(heads):
            if vectors:
                same = embeddings.cosine(vectors[number], vectors[head]) >= SAME_PAIN
            else:
                same = factcheck.similar_text(row["question"], rows[head]["question"], 0.6)
            if same:
                target = merged[position]
                break
        if target is None:
            merged.append(row)
            heads.append(number)
        else:
            target["demand"] = round(target["demand"] + row["demand"], 2)
            target["size"] += row["size"]
            target["examples"] = (target["examples"] + row["examples"])[:8]
    return merged


def score_row(row):
    videos = search_videos(row["question"])
    views = []
    for video in videos:
        views.append(video["views"])
    row["interest"] = median(views)
    row["coverage"] = coverage(row["question"], videos)
    row["top_videos"] = videos[:3]
    row["opportunity"] = score(row)


def build_rows(clusters, items, niche):
    clusters = sorted(clusters, key=lambda group: -demand_of(group, items))[:LABELED_CLUSTERS]
    rows = []
    for number, group in enumerate(clusters):
        trace.step("audience", f"cluster {number + 1}/{len(clusters)}")
        row = labeled_row(group, items, niche)
        if row:
            rows.append(row)
    rows = merge_duplicates(rows)
    rows.sort(key=lambda row: -row["demand"])
    for number, row in enumerate(rows[:SCORED_CLUSTERS]):
        trace.step("audience", f"score {number + 1}/{min(len(rows), SCORED_CLUSTERS)}")
        score_row(row)
    rows.sort(key=lambda row: (-row["opportunity"], -row["demand"]))
    return rows


# ---------------------------------------------------------------- report


def markdown_report(report):
    out = [
        "# Demanda — " + report["niche"],
        "",
        "Sementes: " + ", ".join(report["seeds"]) + " · " + report["created"],
        "Itens reais: " + str(report["items"]) + " (buscas e comentários) · método em "
        "`esteira/audience.py`",
        "",
        "| # | Dor / pergunta | Demanda | Views medianas | Cobertura | Oportunidade |",
        "|---|---|---|---|---|---|",
    ]
    for number, row in enumerate(report["clusters"], 1):
        cells = [
            str(number),
            "**" + row["label"] + "**: " + row["question"],
            str(row["demand"]),
            str(int(row["interest"])),
            str(row["coverage"]),
            str(row["opportunity"]),
        ]
        out.append("| " + " | ".join(cells) + " |")
    out.append("")
    for number, row in enumerate(report["clusters"], 1):
        out += [
            "## " + str(number) + ". " + row["label"],
            "",
            "- Dor: " + row["pain"],
            "- Ângulo de vídeo: " + row["angle"],
            "- O que as pessoas escreveram:",
        ]
        for example in row["examples"]:
            out.append("  - (" + example["kind"] + ") " + example["text"][:200].replace("\n", " "))
        out.append("")
    return "\n".join(out)


def slug(text):
    return scriptwriter._slug(text).replace(" ", "-")[:60] or "niche"


def save(report, channel):
    name = slug(report["niche"])
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / (name + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1))
    markdown = markdown_report(report)
    (OUTPUT / (name + ".md")).write_text(markdown)
    if channel:
        folder = scriptwriter._vault() / "Notas/Empreendimento/YouTube" / channel / "Audiência"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ("Demanda — " + report["niche"] + ".md")).write_text(markdown)
    return OUTPUT / (name + ".md")


def run(seeds, niche="", channel=""):
    niche = niche or seeds[0]
    items, videos = collect(seeds)
    print(f"  {len(items)} items collected")
    items = add_facets(items, niche)
    print(f"  {len(items)} relevant items")
    rows = build_rows(cluster(items), items, niche)
    report = {
        "niche": niche,
        "seeds": seeds,
        "created": datetime.now().isoformat(timespec="seconds"),
        "items": len(items),
        "clusters": rows,
        "seed_videos": videos,
    }
    path = save(report, channel)
    print(f"  {len(rows)} clusters → {path}")
    return report
