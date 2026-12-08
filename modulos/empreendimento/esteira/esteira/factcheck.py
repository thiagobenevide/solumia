"""Truth gate for vault scripts (Phase 1 of docs/research/ROADMAP.md), local LLM only.

`./dark factcheck <channel:N | script.md>`:
1. Each spoken line is split into self-contained atomic claims typed fact / opinion / framing
   (FActScore; SAFE "revise to be self-contained").
2. Evidence: the PDFs cited in the line's `[!cite]` blocks (all the script's PDFs when the line has
   none), split at sentence boundaries into ~400-token chunks; the chunks closest to the claim are
   judged one by one and the best label wins (MiniCheck: chunk the grounding document, max score).
3. The judge sees only the claim and one chunk, never the script (factored Chain-of-Verification);
   labels follow SciFact (supported / refuted / not_enough_info) with the deciding sentence,
   which must exist word for word in the chunk or the verdict does not count.
4. Deterministic checks: numbers absent from the evidence; opinion without an explicit marker;
   citation that supports nothing in its line (ALCE citation precision).
Report: `cache/factcheck/<script>.json` and `.md`; exit code 1 when a claim is refuted or
unsupported.
"""
import json
import math
import re
import tomllib
from datetime import datetime
from pathlib import Path
from typing import Literal

import pymupdf
from pydantic import BaseModel, Field

from esteira.ai import local
from esteira.core import trace
from esteira.project import CACHE, ROOT
from esteira.sources import obsidian

OUTPUT = CACHE / "factcheck"
CHUNK_WORDS = 300  # ~400 tokens, the MiniCheck chunk size
TOP_CHUNKS = 3
MIN_EVIDENCE_MATCH = 0.85
OPINION_MARKERS = (
    "na minha leitura", "na minha opinião", "na minha visão", "minha opinião", "eu acho",
    "eu acredito",
    "eu entendo", "eu vejo", "a meu ver", "pra mim", "para mim", "leitura minha", "eu interpreto",
    "na minha interpretação", "eu penso",
)
BLOCKING = ("refuted", "not_enough_info", "unverified_evidence")
WORD = re.compile(r"[a-z0-9]+")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*\s*%?")
REFERENCES = re.compile(r"^\s*(References|REFERENCES|Bibliography|BIBLIOGRAPHY|Works Cited|"
                        r"Referências|REFERÊNCIAS|Literature Cited)\s*$", re.M)


class Claim(BaseModel):
    texto: str = Field(max_length=400)
    en: str = Field(max_length=400)
    kind: Literal["fact", "opinion", "framing"]


class Claims(BaseModel):
    claims: list[Claim] = Field(min_length=1, max_length=8)


class Verdict(BaseModel):
    label: Literal["supported", "refuted", "not_enough_info"]
    evidence: str = Field(max_length=800)
    reason: str = Field(max_length=300)


# ---------------------------------------------------------------- script and sources

def _sources_config():
    return tomllib.loads((ROOT / "config.toml").read_text())["fontes"]


def resolve_pdf(relative, cfg):
    vault = Path(cfg["vault"]).expanduser()
    path = vault / relative
    if path.exists():
        return path
    articles = Path(cfg["artigos"]).expanduser()
    for found in articles.rglob(Path(relative).name):
        return found
    return None


def load_script(md):
    """(title, speeches [{index, part, text}], quotes) of a vault script."""
    title, lines, _notes, _sources, quotes = obsidian.convert(Path(md).read_text())
    speeches = []
    for line in lines:
        if "fala" in line:
            speeches.append({"index": len(speeches), "part": line["parte"], "text": line["fala"]})
    return title, speeches, quotes


def split_sentences(text):
    text = re.sub(r"-\n(?=[a-z])", "", text)
    text = re.sub(r"\s+", " ", text)
    return re.split(r"(?<=[.!?])\s+(?=[A-Z(])", text)


def body_text(page):
    """Page text up to a references heading (bibliographies are not evidence); (text, ended)."""
    text = page.get_text()
    match = REFERENCES.search(text)
    if match:
        return text[:match.start()], True
    return text, False


def chunk_pdf(path):
    """~CHUNK_WORDS-word chunks at sentence boundaries, before the references: [{page, text}]."""
    chunks = []
    words = 0
    current = []
    first_page = 1
    for page_index, page in enumerate(pymupdf.open(path)):
        text, ended = body_text(page)
        for sentence in split_sentences(text):
            if not current:
                first_page = page_index + 1
            current.append(sentence)
            words += len(sentence.split())
            if words >= CHUNK_WORDS:
                chunks.append({"page": first_page, "text": " ".join(current)})
                current = []
                words = 0
        if ended:
            break
    if current:
        chunks.append({"page": first_page, "text": " ".join(current)})
    return chunks


# ---------------------------------------------------------------- retrieval (lexical, English)

def tokens(text):
    return WORD.findall(text.lower())


def document_frequencies(chunks):
    frequencies = {}
    for chunk in chunks:
        for token in set(tokens(chunk["text"])):
            frequencies[token] = frequencies.get(token, 0) + 1
    return frequencies


def overlap_score(query_tokens, chunk, frequencies, total):
    chunk_tokens = set(tokens(chunk["text"]))
    score = 0.0
    for token in set(query_tokens):
        if token in chunk_tokens:
            score += math.log(1 + total / frequencies.get(token, 1))
    return score


def closest_chunks(claim_en, pool, limit=TOP_CHUNKS):
    """pool: [(source, chunk)] → the `limit` best by idf-weighted overlap."""
    if not pool:
        return []
    chunks = []
    for _source, chunk in pool:
        chunks.append(chunk)
    frequencies = document_frequencies(chunks)
    query = tokens(claim_en)
    ranked = []
    for source, chunk in pool:
        ranked.append((overlap_score(query, chunk, frequencies, len(chunks)), source, chunk))
    ranked.sort(key=lambda item: -item[0])
    return ranked[:limit]


# ---------------------------------------------------------------- checks

def normalized_words(text):
    return tokens(text)


def evidence_in_chunk(evidence, chunk_text):
    """The judge's sentence must exist in the chunk (share of its words present in it)."""
    wanted = normalized_words(evidence)
    if not wanted:
        return False
    available = set(normalized_words(chunk_text))
    found = 0
    for word in wanted:
        if word in available:
            found += 1
    return found / len(wanted) >= MIN_EVIDENCE_MATCH


def similar_text(a, b, threshold=0.8):
    """Same sentence in other words order/punctuation (Jaccard of word sets)."""
    first = set(tokens(a))
    second = set(tokens(b))
    if not first or not second:
        return False
    return len(first & second) / len(first | second) >= threshold


def numbers_of(text):
    found = set()
    for raw in NUMBER.findall(text):
        digits = re.sub(r"\D", "", raw)
        if len(digits) > 1 and not re.fullmatch(r"(19|20)\d\d", digits):
            found.add(digits)
    return found


def has_opinion_marker(text):
    lowered = text.lower()
    return any(marker in lowered for marker in OPINION_MARKERS)


def decompose(speech, previous):
    answer = local.ask(local.prompt("factcheck_claims", fala=speech, anterior=previous), Claims,
                       max_tokens=900, operation="factcheck")
    if answer is None:
        return []
    return answer.claims


def judge(claim_en, source, chunk):
    label = source["label"] + ", p. " + str(chunk["page"])
    today = datetime.now().strftime("%Y-%m-%d")
    text = local.prompt("factcheck_verify", fonte=label, trecho=chunk["text"], claim=claim_en,
                        hoje=today)
    return local.ask(text, Verdict, max_tokens=500, operation="factcheck")


def verify_claim(claim, pool):
    """Best verdict over the closest chunks: supported > refuted > not_enough_info."""
    best = {"label": "not_enough_info", "evidence": "", "reason": "no chunk supports it",
            "source": None}
    for _score, source, chunk in closest_chunks(claim.en, pool):
        verdict = judge(claim.en, source, chunk)
        if verdict is None:
            continue
        where = {"file": source["file"], "label": source["label"], "page": chunk["page"]}
        result = {"label": verdict.label, "evidence": verdict.evidence, "reason": verdict.reason,
                  "source": where}
        grounded = evidence_in_chunk(verdict.evidence, chunk["text"])
        if verdict.label != "not_enough_info" and not grounded:
            result["label"] = "unverified_evidence"
            result["reason"] = "the quoted evidence is not in the document: " + verdict.reason
        if result["label"] == "supported":
            return result
        if result["label"] == "refuted" and best["label"] != "refuted":
            best = result
    return best


# ---------------------------------------------------------------- per line

def source_of(quote, cfg):
    path = resolve_pdf(quote["arquivo"], cfg)
    label = quote.get("autores", "?") + " (" + quote.get("ano", "?") + ")"
    return {"file": str(path) if path else quote["arquivo"], "label": label, "path": path,
            "en": quote.get("en", ""), "page": quote.get("pagina")}


def pool_of(sources, chunk_cache):
    pool = []
    for source in sources:
        path = source["path"]
        if path is None:
            continue
        if str(path) not in chunk_cache:
            chunk_cache[str(path)] = chunk_pdf(path)
        for chunk in chunk_cache[str(path)]:
            pool.append((source, chunk))
    return pool


def line_sources(speech, quotes, all_sources):
    own = []
    for quote, source in zip(quotes, all_sources, strict=True):
        if quote.get("fala") == speech["index"]:
            own.append(source)
    return own


def part_sources(speech, quotes, all_sources):
    """Citations of the same part: the narration keeps talking about the study cited before."""
    same = []
    for quote, source in zip(quotes, all_sources, strict=True):
        if quote.get("parte") == speech["part"]:
            same.append(source)
    return same


def evidence_pool(speech, quotes, all_sources, all_pool, chunk_cache):
    """(pool, scope): own citations, else the part's, else the whole script's."""
    own = line_sources(speech, quotes, all_sources)
    if own:
        return pool_of(own, chunk_cache), "own"
    same = part_sources(speech, quotes, all_sources)
    if same:
        return pool_of(same, chunk_cache), "part"
    return all_pool, "script"


def check_numbers(speech, claims_out, own_sources):
    evidence_text = ""
    for claim in claims_out:
        evidence_text += " " + claim.get("evidence", "")
    for source in own_sources:
        evidence_text += " " + source["en"]
    missing = numbers_of(speech["text"]) - numbers_of(evidence_text)
    if missing:
        return {"kind": "number_without_evidence", "detail": ", ".join(sorted(missing))}
    return None


def citation_issues(own_sources, claims_out):
    issues = []
    for source in own_sources:
        used = False
        for claim in claims_out:
            found = claim.get("source") or {}
            if claim.get("label") == "supported" and found.get("file") == source["file"]:
                used = True
        if not used:
            issues.append({"kind": "citation_supports_nothing", "detail": source["label"]})
    return issues


def check_speech(speech, previous, own_sources, pool, scope):
    claims_out = []
    issues = []
    opinions = []
    for claim in decompose(speech["text"], previous):
        item = {"texto": claim.texto, "en": claim.en, "kind": claim.kind}
        if claim.kind == "fact":
            item.update(verify_claim(claim, pool))
            if item["label"] == "refuted" and scope == "script":
                # a source cited elsewhere in the script cannot refute an uncited line
                item["label"] = "not_enough_info"
                item["reason"] = "no citation for this line; " + item["reason"]
        if claim.kind == "opinion":
            opinions.append(claim.texto)
        claims_out.append(item)
    if opinions and not has_opinion_marker(speech["text"]):
        issues.append({"kind": "unmarked_opinion", "detail": "; ".join(opinions)})
    number_issue = check_numbers(speech, claims_out, own_sources)
    if number_issue:
        issues.append(number_issue)
    issues += citation_issues(own_sources, claims_out)
    return {**speech, "claims": claims_out, "issues": issues, "cited": bool(own_sources),
            "evidence_scope": scope}


# ---------------------------------------------------------------- report

def summarize(lines):
    counts = {}
    for line in lines:
        for claim in line["claims"]:
            key = claim.get("label", claim["kind"])
            counts[key] = counts.get(key, 0) + 1
        for issue in line["issues"]:
            counts[issue["kind"]] = counts.get(issue["kind"], 0) + 1
    return counts


def blocking_count(lines):
    total = 0
    for line in lines:
        for claim in line["claims"]:
            if claim.get("label") in BLOCKING:
                total += 1
    return total


def markdown_report(report):
    out = ["# Fact-check: " + report["title"], "", "Script: `" + report["script"] + "`",
           "Model: " + report["model"] + " · " + report["created"], ""]
    out.append("Summary: " + json.dumps(report["summary"], ensure_ascii=False))
    out.append("")
    for line in report["lines"]:
        flagged = []
        for claim in line["claims"]:
            if claim.get("label") in BLOCKING:
                flagged.append(claim)
        if not flagged and not line["issues"]:
            continue
        out.append("## Line " + str(line["index"] + 1) + " (part " + str(line["part"]) + ")")
        out.append("> " + line["text"])
        for claim in flagged:
            source = claim.get("source") or {}
            where = source.get("label", "")
            if source.get("page"):
                where += " p." + str(source["page"])
            out.append("- **" + claim["label"] + "**: " + claim["texto"] + " — " + claim["reason"]
                       + (" [" + where + "]" if where else ""))
        for issue in line["issues"]:
            out.append("- **" + issue["kind"] + "**: " + issue["detail"])
        out.append("")
    return "\n".join(out)


def run(md):
    md = Path(md)
    cfg = _sources_config()
    title, speeches, quotes = load_script(md)
    all_sources = []
    for quote in quotes:
        all_sources.append(source_of(quote, cfg))
    chunk_cache = {}
    all_pool = pool_of(all_sources, chunk_cache)
    lines = []
    previous = ""
    for speech in speeches:
        trace.step("factcheck", "line " + str(speech["index"] + 1) + "/" + str(len(speeches)))
        own = line_sources(speech, quotes, all_sources)
        pool, scope = evidence_pool(speech, quotes, all_sources, all_pool, chunk_cache)
        lines.append(check_speech(speech, previous, own, pool, scope))
        previous = speech["text"]
    report = {"title": title or md.stem, "script": str(md), "model": local.TEXT,
              "created": datetime.now().isoformat(timespec="seconds"),
              "summary": summarize(lines), "blocking": blocking_count(lines), "lines": lines}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / (md.stem + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1))
    (OUTPUT / (md.stem + ".md")).write_text(markdown_report(report))
    return report


# ---------------------------------------------------------------- annotate the vault script

ANNOTATION = "> [!warning] Fact-check"


def strip_annotations(text, header=ANNOTATION):
    """Removes callouts written by a previous `annotate` (the header line and its `>` lines)."""
    out = []
    skipping = False
    for line in text.splitlines():
        if line.startswith(header):
            skipping = True
            continue
        if skipping and line.startswith(">"):
            continue
        skipping = False
        out.append(line)
    return "\n".join(out) + "\n"


def annotation_lines(line):
    notes = []
    for claim in line["claims"]:
        if claim.get("label") in BLOCKING:
            note = claim["texto"] + " — " + claim["reason"]
            notes.append("> - **" + claim["label"] + "**: " + note)
    for issue in line["issues"]:
        notes.append("> - **" + issue["kind"] + "**: " + issue["detail"])
    if not notes:
        return []
    return [ANNOTATION] + notes


def annotate(md, report):
    """Writes a `> [!warning] Fact-check` callout under every flagged line of the script."""
    pending = {}
    for line in report["lines"]:
        notes = annotation_lines(line)
        if notes:
            pending[line["text"]] = notes
    write_callouts(md, pending, ANNOTATION)


def write_callouts(md, pending, header):
    """pending: {spoken text: callout lines}; old callouts with this header are replaced."""
    md = Path(md)
    out = []
    for raw in strip_annotations(md.read_text(), header).splitlines():
        out.append(raw)
        match = obsidian.RE_SPEECH.match(raw)
        if match and obsidian._inline(match.group(1)) in pending:
            out += pending.pop(obsidian._inline(match.group(1)))
    md.write_text("\n".join(out) + "\n")


# ---------------------------------------------------------------- gold set (measuring the gate)

GOLD = OUTPUT / "gold.md"
GOLD_LINE = re.compile(r"^- \[(?P<mark>[ xX])\] \*\*(?P<label>\w+)\*\*")


def gold_export(limit=100):
    """Checklist of fact claims from every report; the person ticks [x] where the gate is right."""
    lines = ["# Fact-check gold set", "",
             "Tick [x] when the gate's label is correct for the claim, then run "
             "`./dark factcheck gold-score`.", ""]
    count = 0
    for path in sorted(OUTPUT.glob("*.json")):
        report = json.loads(path.read_text())
        for line in report.get("lines", []):
            for claim in line["claims"]:
                if claim["kind"] != "fact" or count >= limit:
                    continue
                source = (claim.get("source") or {}).get("label", "no source")
                evidence = claim.get("evidence", "")[:200].replace("\n", " ")
                lines.append("- [ ] **" + claim["label"] + "** " + claim["texto"] + " — " + source
                             + (" — evidence: " + evidence if evidence else ""))
                count += 1
    GOLD.write_text("\n".join(lines) + "\n")
    return count


def gold_score():
    """Share of correct labels per gate label, from the ticked checklist."""
    totals = {}
    for line in GOLD.read_text().splitlines():
        match = GOLD_LINE.match(line)
        if not match:
            continue
        row = totals.setdefault(match["label"], {"right": 0, "total": 0})
        row["total"] += 1
        if match["mark"] in "xX":
            row["right"] += 1
    for row in totals.values():
        row["accuracy"] = round(row["right"] / row["total"], 3)
    return totals
