"""Plain-language corrections of an episode's edit (Phase 7 of docs/research/ROADMAP.md).

`./dark fix <episode> "troca a imagem em 2:31 por algo sobre inflação" [--dry-run]`
- The scenes become a compact text (id, time, media type, search, spoken text), like LAVE's language
  descriptions of the footage; times said in the request ("2:31") narrow the scenes shown.
- The local LLM turns the request into the same JSON Lines that `./dark adjust` applies (fields in
  `summary.EDITABLE` only); Python validates every edit before applying.
- What the plan cannot express (recut, reorder) is answered as `unsupported`, never guessed.
- Every correction is appended to `cache/corrections.jsonl` (request, edits): user corrections
  are the training signal for the small model (*Visual Editing with LLM-based Tool Chaining*).
"""

import json
import re
import tempfile
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from esteira import summary
from esteira.ai import local
from esteira.project import CACHE

LOG = CACHE / "corrections.jsonl"
WINDOW = 20.0
TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b")


class Edit(BaseModel):
    id: int
    busca_en: str | None = Field(default=None, max_length=120)
    busca: str | None = Field(default=None, max_length=120)
    tipo: Literal["video", "imagem"] | None = None
    destaques: list[str] | None = Field(default=None, max_length=4)


class Plan(BaseModel):
    edits: list[Edit] = Field(max_length=30)
    unsupported: str = Field(default="", max_length=400)


def times_in(request):
    seconds = []
    for minutes, secs in TIME.findall(request):
        seconds.append(int(minutes) * 60 + int(secs))
    return seconds


def relevant_scenes(scenes, request):
    moments = times_in(request)
    if not moments:
        return scenes
    selected = []
    for scene in scenes:
        for moment in moments:
            if scene["inicio"] - WINDOW <= moment <= scene["fim"] + WINDOW:
                selected.append(scene)
                break
    return selected or scenes


def clock(seconds):
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def describe(scenes):
    lines = []
    for scene in scenes:
        media = scene.get("midia_tipo") or "none"
        lines.append(
            f"{scene['id']} | {clock(scene['inicio'])}-{clock(scene['fim'])} | {scene['tipo']}"
            f" (got {media}) | search: {scene.get('busca_en') or ''} | says: "
            + scene["texto"][:160]
        )
    return "\n".join(lines)


def to_lines(edits, valid_ids):
    """JSON Lines for `summary.adjust`, only known scenes and only the fields that were set."""
    lines = []
    for edit in edits:
        if edit.id not in valid_ids:
            continue
        data = edit.model_dump(exclude_none=True)
        if len(data) > 1:
            lines.append(json.dumps(data, ensure_ascii=False))
    return lines


def log(project, request, lines, unsupported):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "episode": str(project.folder_path),
        "request": request,
        "edits": lines,
        "unsupported": unsupported,
    }
    with LOG.open("a") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def fix(project, request, dry_run=False):
    plan = project.load_json("plano.json")
    scenes = relevant_scenes(plan["cenas"], request)
    text = local.prompt("fix_request", pedido=request, cenas=describe(scenes))
    answer = local.ask(text, Plan, max_tokens=1500, operation="editor")
    if answer is None:
        raise SystemExit("the local LLM did not answer; try rephrasing the request")
    valid_ids = set()
    for scene in scenes:
        valid_ids.add(scene["id"])
    lines = to_lines(answer.edits, valid_ids)
    for line in lines:
        print("  " + line)
    if answer.unsupported:
        print("  not possible here: " + answer.unsupported)
    if dry_run or not lines:
        return lines
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as handle:
        handle.write("\n".join(lines) + "\n")
    summary.adjust(project, handle.name)
    log(project, request, lines, answer.unsupported)
    print("  plan updated: run the media and assemble stages again to see it in the video")
    return lines
