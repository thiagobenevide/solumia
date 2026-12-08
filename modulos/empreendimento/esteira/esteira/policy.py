"""Policy gate: YouTube Community Guidelines and advertiser-friendly rules (Phase 3 of
docs/research/ROADMAP.md), local models only.

`./dark policy <episode | channel:N | script.md> [--annotate]`
- Text: script lines, title and description, in numbered batches, against a policy taxonomy
  written in the prompt (Llama Guard: the policy is part of the input, so it can follow
  YouTube's categories).
  A violation counts only if its quote is really in the numbered line (no invented problems).
- Images (episode only): thumbnails and frames sampled from `final.mp4`, one by one, with the vision
  model and a visual taxonomy (LlavaGuard: custom policies on a local VLM), including the disclosure
  rule for realistic synthetic content.
Report: `cache/policy/<name>.json` and `.md`; exit code 1 when a `high` severity item exists.
"""
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from esteira import factcheck
from esteira.ai import local
from esteira.core import trace
from esteira.project import CACHE

OUTPUT = CACHE / "policy"
BATCH = 12
FRAMES = 10
ANNOTATION = "> [!danger] Policy"
Severity = Literal["high", "medium", "low"]


class TextViolation(BaseModel):
    line: int
    category: str = Field(max_length=4)
    severity: Severity
    quote: str = Field(max_length=400)
    reason: str = Field(max_length=300)
    fix: str = Field(max_length=300)


class TextReview(BaseModel):
    violations: list[TextViolation] = Field(max_length=12)


class ImageViolation(BaseModel):
    category: str = Field(max_length=4)
    severity: Severity
    what: str = Field(max_length=300)
    fix: str = Field(max_length=300)


class ImageReview(BaseModel):
    violations: list[ImageViolation] = Field(max_length=6)


# ---------------------------------------------------------------- text

def numbered(segments):
    lines = []
    for number, segment in enumerate(segments):
        lines.append(str(number) + ". [" + segment["where"] + "] " + segment["text"])
    return "\n".join(lines)


def review_batch(segments):
    """Violations of one batch whose quote is really in the line they point to."""
    today = datetime.now().strftime("%Y-%m-%d")
    text = local.prompt("policy_text", texto=numbered(segments), hoje=today)
    answer = local.ask(text, TextReview, max_tokens=1500, operation="policy")
    kept = []
    if answer is None:
        return kept
    for violation in answer.violations:
        if not 0 <= violation.line < len(segments):
            continue
        segment = segments[violation.line]
        if factcheck.evidence_in_chunk(violation.quote, segment["text"]):
            item = violation.model_dump()
            item["where"] = segment["where"]
            item["text"] = segment["text"]
            kept.append(item)
    return kept


def review_text(segments):
    found = []
    for start in range(0, len(segments), BATCH):
        end = min(start + BATCH, len(segments))
        trace.step("policy", f"text {start + 1}-{end}/{len(segments)}")
        found += review_batch(segments[start:start + BATCH])
    return found


def script_segments(md, title):
    _title, speeches, _quotes = factcheck.load_script(md)
    segments = [{"where": "title", "text": title or _title or Path(md).stem}]
    for speech in speeches:
        segments.append({"where": "line " + str(speech["index"] + 1), "text": speech["text"]})
    return segments


# ---------------------------------------------------------------- images

def video_duration(video):
    result = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                             "default=nw=1:nk=1", str(video)], capture_output=True, text=True)
    try:
        return float(result.stdout.strip())
    except ValueError:
        return 0.0


def sample_frames(video, folder):
    """FRAMES evenly spaced frames (skipping the first and last 2%), as JPEG files."""
    duration = video_duration(video)
    folder.mkdir(parents=True, exist_ok=True)
    frames = []
    if duration <= 0:
        return frames
    for k in range(FRAMES):
        moment = duration * (0.02 + 0.96 * k / max(1, FRAMES - 1))
        target = folder / f"frame_{k:02d}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{moment:.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", "scale=768:-2", str(target)], check=False)
        if target.exists():
            frames.append((f"frame at {int(moment // 60)}:{int(moment % 60):02d}", target))
    return frames


def review_image(where, path, title):
    text = local.prompt("policy_image", onde=where, titulo=title)
    answer = local.ask(text, ImageReview, model=local.VISION, images=[str(path)], max_tokens=800,
                       operation="policy")
    found = []
    if answer is None:
        return found
    for violation in answer.violations:
        item = violation.model_dump()
        item["where"] = where
        item["image"] = str(path)
        found.append(item)
    return found


def episode_images(project):
    images = []
    for name in ["thumb.png", "thumb_1.png", "thumb_2.png", "thumb_3.png"]:
        path = project.path_of(name)
        if path.exists():
            images.append(("thumbnail " + name, path))
    video = project.path_of("final.mp4")
    if video.exists():
        images += sample_frames(video, OUTPUT / "frames" / project.folder_path.name)
    return images


# ---------------------------------------------------------------- report

def count_by_severity(items):
    counts = {"high": 0, "medium": 0, "low": 0}
    for item in items:
        counts[item["severity"]] += 1
    return counts


def markdown_report(report):
    out = ["# Policy check: " + report["name"], "", "Created " + report["created"], "",
           "Summary: " + json.dumps(report["summary"]), ""]
    for item in report["text"] + report["images"]:
        detail = item.get("quote") or item.get("what", "")
        head = "- **" + item["severity"] + " " + item["category"] + "** (" + item["where"] + "): "
        out.append(head + detail + " — " + item.get("reason", "") + " Fix: " + item["fix"])
    return "\n".join(out) + "\n"


def save(name, text_items, image_items):
    report = {"name": name, "created": datetime.now().isoformat(timespec="seconds"),
              "summary": count_by_severity(text_items + image_items),
              "text": text_items, "images": image_items}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / (name + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=1))
    (OUTPUT / (name + ".md")).write_text(markdown_report(report))
    return report


def annotate(md, report):
    pending = {}
    for item in report["text"]:
        if not item["where"].startswith("line "):
            continue
        note = "> - **" + item["severity"] + " " + item["category"] + "**: " + item["reason"]
        pending.setdefault(item["text"], [ANNOTATION]).append(note + " Fix: " + item["fix"])
    factcheck.write_callouts(md, pending, ANNOTATION)


def check_script(md):
    return save(Path(md).stem, review_text(script_segments(md, "")), [])


def check_episode(project):
    md = project.path_of("roteiro_original.md")
    title = project.cfg.get("titulo", "")
    segments = script_segments(md, title) if md.exists() else []
    description = project.path_of("descricao.txt")
    if description.exists():
        segments.append({"where": "description", "text": description.read_text()[:1500]})
    title = title or (segments[0]["text"] if segments else project.folder_path.name)
    image_items = []
    for where, path in episode_images(project):
        trace.step("policy", where)
        image_items += review_image(where, path, title)
    name = project.folder_path.parent.name + "-" + project.folder_path.name
    return save(name, review_text(segments), image_items)


# ---------------------------------------------------------------- bench

BENCH = Path(__file__).parent / "ai" / "benches" / "policy_cases.jsonl"


def load_cases():
    cases = []
    for line in BENCH.read_text().splitlines():
        if line.strip():
            cases.append(json.loads(line))
    return cases


def bench_scores(cases, flagged):
    """Recall on violations (any severity) and false alarms on clean lines (medium or high)."""
    caught = 0
    false_alarms = 0
    violations = 0
    for number, case in enumerate(cases):
        severities = flagged.get(number, [])
        if case["violation"]:
            violations += 1
            if severities:
                caught += 1
        elif "high" in severities or "medium" in severities:
            false_alarms += 1
    clean = len(cases) - violations
    return {"recall": round(caught / max(1, violations), 3),
            "false_alarm_rate": round(false_alarms / max(1, clean), 3),
            "caught": caught, "violations": violations, "false_alarms": false_alarms,
            "clean": clean}


def bench():
    """Policy gate on the 100 labeled cases (50 violating, 50 clean); target: recall ≥ 0.9."""
    cases = load_cases()
    segments = []
    for number, case in enumerate(cases):
        segments.append({"where": "case " + str(number), "text": case["text"]})
    flagged = {}
    for item in review_text(segments):
        number = int(item["where"].split()[1])
        flagged.setdefault(number, []).append(item["severity"])
    scores = bench_scores(cases, flagged)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    result = {"scores": scores, "flagged": flagged}
    (OUTPUT / "bench.json").write_text(json.dumps(result, indent=1))
    return scores
