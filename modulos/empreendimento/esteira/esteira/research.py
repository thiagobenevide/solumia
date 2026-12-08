"""Research pack for a video (Phase 2 of docs/research/ROADMAP.md), local LLM only.

`./dark research "<topic>" [--hook TEXT]` and, inside `./dark script`, `facts_for_line(line)`:
1. Questions from several perspectives before searching (STORM): magnitude, mechanism, who, counter,
   limits, action, Brazil; each with an English academic query.
2. Open-access papers per question (OpenAlex, downloaded by the vault's `artigo baixar`).
3. Every PDF split into ~400-token chunks (same chunks as the fact-check gate); the chunks
   closest to each question by EmbeddingGemma (lexical fallback) go to the model
   (PaperQA/OpenScholar: retrieve, then answer only from the passages; best passages first,
   *Lost in the Middle*).
4. The model answers with findings, each backed by one sentence copied from a chunk; Python keeps
   only findings whose sentence is really in that chunk, then `artigo citar` builds the `[!cite]`
   block (which checks the PDF page again). Unanswered questions are listed: the script must not
   state them.
Pack: `cache/research/<slug>.json` and `.md`.
"""
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from esteira import factcheck, scriptwriter
from esteira.ai import embeddings, local
from esteira.core import trace
from esteira.project import CACHE

OUTPUT = CACHE / "research"
QUESTIONS = 9
MAX_SOURCES = 8
PER_SEARCH = 6
TOP_CHUNKS = 4
MIN_CITATIONS = 5
RELEVANT_TITLE = 0.32  # EmbeddingGemma topic×title; calibrated 2026-12-07 (off-topic hits ≤ 0.30)


class Question(BaseModel):
    perspective: str = Field(max_length=40)
    question: str = Field(max_length=300)
    search: str = Field(max_length=120)


class Questions(BaseModel):
    questions: list[Question] = Field(min_length=3, max_length=14)


class Finding(BaseModel):
    chunk: int
    evidence: str = Field(max_length=700)
    pt: str = Field(max_length=400)
    finding: str = Field(max_length=300)
    kind: Literal["result", "mechanism", "limitation", "counter_evidence", "context"]


class Answer(BaseModel):
    answered: bool
    findings: list[Finding] = Field(max_length=3)


# ---------------------------------------------------------------- 1-2. questions and sources

def plan_questions(topic, hook):
    text = local.prompt("research_questions", tema=topic, gancho=hook or topic, n=QUESTIONS)
    answer = local.ask(text, Questions, max_tokens=1500, operation="research")
    if answer is None:
        return []
    return answer.questions


def has_pdf_link(work):
    return bool((work.get("best_oa_location") or {}).get("pdf_url"))


def relevant_titles(works, topic, search):
    """Drops works whose title is off the topic (keyword hits from other fields), best first."""
    if not topic or not works or not embeddings.available():
        return works
    titles = []
    for work in works:
        titles.append(work.get("title") or "")
    vectors = embeddings.vectors(titles)
    wanted = embeddings.vectors([topic + ". " + search], prefix=embeddings.QUERY)
    if not vectors or not wanted:
        return works
    scored = []
    for work, vector in zip(works, vectors, strict=True):
        score = embeddings.cosine(wanted[0], vector)
        if score >= RELEVANT_TITLE:
            scored.append((score, work))
    scored.sort(key=lambda pair: -pair[0])
    kept = []
    for _, work in scored:
        kept.append(work)
    return kept


def find_works(search, topic=""):
    """Open, cited, on-topic works for the search; those with a direct PDF link first."""
    with_pdf = []
    others = []
    params = {"search": search, "per_page": 25, "sort": "relevance_score:desc",
              "filter": "is_oa:true,type:article|preprint|report"}
    candidates = []
    for work in scriptwriter._openalex(params):
        if work.get("doi") and (work.get("cited_by_count") or 0) >= MIN_CITATIONS:
            candidates.append(work)
    for work in relevant_titles(candidates, topic, search):
        if has_pdf_link(work):
            with_pdf.append(work)
        else:
            others.append(work)
    return (with_pdf + others)[:PER_SEARCH]


def gather_sources(searches, topic=""):
    """Open PDFs for the searches, round-robin so every question gets a chance."""
    queues = []
    for search in searches:
        trace.step("openalex", search)
        queues.append(find_works(search, topic))
    seen = set()
    sources = []
    depth = 0
    while len(sources) < MAX_SOURCES and depth < PER_SEARCH:
        for works in queues:
            if depth >= len(works) or len(sources) >= MAX_SOURCES:
                continue
            doi = works[depth]["doi"].lower()
            if doi in seen:
                continue
            seen.add(doi)
            source = scriptwriter.open_source(works[depth])
            if source:
                sources.append(source)
        depth += 1
    return sources


# ---------------------------------------------------------------- 3. chunks and retrieval

def build_chunks(sources):
    chunks = []
    vault = scriptwriter._vault()
    for index, source in enumerate(sources):
        path = vault / source["arquivo"]
        if not path.exists():
            continue
        for chunk in factcheck.chunk_pdf(path):
            chunks.append({"source": index, "page": chunk["page"], "text": chunk["text"]})
    return chunks


def embed_chunks(chunks):
    texts = []
    for chunk in chunks:
        texts.append(chunk["text"])
    if not texts or not embeddings.available():
        return None
    return embeddings.vectors(texts, prefix=embeddings.DOCUMENT)


def closest(question, chunks, chunk_vectors):
    """Indexes of the TOP_CHUNKS chunks closest to the question."""
    if chunk_vectors:
        text = question.question + " " + question.search
        query = embeddings.vectors([text], prefix=embeddings.QUERY)
        if query:
            ranked = []
            for index, vector in enumerate(chunk_vectors):
                ranked.append((embeddings.cosine(query[0], vector), index))
            ranked.sort(reverse=True)
            indexes = []
            for _score, index in ranked[:TOP_CHUNKS]:
                indexes.append(index)
            return indexes
    pool = []
    for index, chunk in enumerate(chunks):
        pool.append((index, chunk))
    indexes = []
    for _score, index, _chunk in factcheck.closest_chunks(question.search, pool, TOP_CHUNKS):
        indexes.append(index)
    return indexes


# ---------------------------------------------------------------- 4. answers and facts

def answer_question(question, picked, chunks, sources):
    lines = []
    for number, index in enumerate(picked):
        chunk = chunks[index]
        source = sources[chunk["source"]]
        lines.append(str(number) + ". [" + scriptwriter.label(source) + ", p. " + str(chunk["page"])
                     + "] " + chunk["text"])
    text = local.prompt("research_answer", perspective=question.perspective,
                        pergunta=question.question, trechos="\n\n".join(lines))
    return local.ask(text, Answer, max_tokens=1500, operation="research")


def grounded_findings(answer, picked, chunks):
    """Findings whose evidence sentence really is in the chunk they point to."""
    kept = []
    if answer is None:
        return kept
    for finding in answer.findings:
        if not 0 <= finding.chunk < len(picked):
            continue
        chunk = chunks[picked[finding.chunk]]
        if factcheck.evidence_in_chunk(finding.evidence, chunk["text"]):
            kept.append((finding, chunk))
    return kept


def evidence_page(source, evidence, fallback):
    from esteira.graphics import pdf

    found = pdf.locate(scriptwriter._vault() / source["arquivo"], evidence)
    if found:
        return found["pagina"] + 1
    return fallback


def cite_block(source, page, evidence, translation):
    name = Path(source["arquivo"]).name
    args = ["citar", name, "-p", page, "-t", evidence, "-r", translation]
    code, block, _ = scriptwriter._article(*args)
    if code:
        return None
    header = "> [!cite] " + scriptwriter.label(source)
    if source.get("revista"):
        header += " — " + source["revista"]
    return re.sub(r"^> \[!cite\] .*$", header, block.strip(), count=1, flags=re.M)


def make_fact(finding, chunk, sources, question, facts):
    source = sources[chunk["source"]]
    for existing in facts:
        if factcheck.similar_text(existing["en"], finding.evidence):
            return None
    page = evidence_page(source, finding.evidence, chunk["page"])
    block = cite_block(source, page, finding.evidence, finding.pt)
    if block is None:
        return None
    return {"id": len(facts), "fonte": source, "en": finding.evidence, "pt": finding.pt,
            "achado": finding.finding, "kind": finding.kind, "pergunta": question.question,
            "pagina": page, "bloco": block}


# ---------------------------------------------------------------- pack

def slug(text):
    return scriptwriter._slug(text).replace(" ", "-")[:60] or "topic"


def markdown_pack(pack):
    out = ["# Research pack: " + pack["topic"], "", "Created " + pack["created"], ""]
    for question in pack["questions"]:
        mark = "answered" if question["facts"] else "NO EVIDENCE (do not state as fact)"
        tag = " (" + question["perspective"] + ", " + mark + ")"
        out.append("## " + question["question"] + tag)
        for fact_id in question["facts"]:
            fact = pack["facts"][fact_id]
            out.append("- [" + fact["kind"] + "] " + fact["achado"] + " — "
                       + scriptwriter.label(fact["fonte"]) + ", p. " + str(fact["pagina"]))
        out.append("")
    out.append("## Sources")
    for source in pack["sources"]:
        name = scriptwriter.label(source)
        out.append("- " + name + ": " + source["titulo"] + ". DOI " + source["doi"])
    return "\n".join(out) + "\n"


def build(topic, hook="", extra_searches=None):
    """Research pack for a topic: {topic, questions, sources, facts}."""
    questions = plan_questions(topic, hook)
    searches = list(extra_searches or [])
    for question in questions:
        searches.append(question.search)
    print(f"  {len(questions)} questions, {len(searches)} searches")
    sources = gather_sources(searches, topic)
    chunks = build_chunks(sources)
    chunk_vectors = embed_chunks(chunks)
    facts = []
    question_rows = []
    for number, question in enumerate(questions, 1):
        trace.step("research", f"question {number}/{len(questions)}: {question.question[:90]}")
        picked = closest(question, chunks, chunk_vectors)
        answer = answer_question(question, picked, chunks, sources) if picked else None
        ids = []
        for finding, chunk in grounded_findings(answer, picked, chunks):
            fact = make_fact(finding, chunk, sources, question, facts)
            if fact:
                facts.append(fact)
                ids.append(fact["id"])
        question_rows.append({"perspective": question.perspective, "question": question.question,
                              "search": question.search, "facts": ids})
    pack = {"topic": topic, "hook": hook, "created": datetime.now().isoformat(timespec="seconds"),
            "questions": question_rows, "sources": sources, "facts": facts}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    name = slug(topic)
    (OUTPUT / (name + ".json")).write_text(json.dumps(pack, ensure_ascii=False, indent=1))
    (OUTPUT / (name + ".md")).write_text(markdown_pack(pack))
    print(f"  {len(sources)} sources, {len(facts)} grounded facts → {OUTPUT / (name + '.md')}")
    return pack


def facts_for_line(line):
    """(sources, facts) for a plan line, in the shape `scriptwriter.write/assemble` expect."""
    pack = build(line["titulo"], line["gancho"], [line["busca"]])
    return pack["sources"], pack["facts"]
