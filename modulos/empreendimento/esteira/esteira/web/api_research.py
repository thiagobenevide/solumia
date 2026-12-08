"""Read-only API over the research-to-production reports (docs/research/ROADMAP.md), for the app.

GET /api/v1/research/{kind}               list of reports (name, modified time, summary)
GET /api/v1/research/{kind}/{name}        the report JSON
GET /api/v1/research/{kind}/{name}/text   the report Markdown
GET /api/v1/research/funnel/{ep}          the episode's whole path, demand to final video
kind: factcheck, policy, audience, ideas, research. Reports are written by the `./dark` commands.
"""
import json
import re
from datetime import datetime
from pathlib import Path

from esteira.core import status
from esteira.project import CACHE, folder_ep
from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

router = APIRouter(prefix="/api/v1/research", tags=["research"])
KINDS = ("factcheck", "policy", "audience", "ideas", "research")
SAFE_NAME = re.compile(r"^[^/\\]+$")
SUMMARY_KEYS = ("summary", "blocking", "niche", "topic", "channel", "title", "name")


def folder(kind):
    if kind not in KINDS:
        raise HTTPException(404, f"unknown report kind: {kind}")
    return CACHE / kind


def report_path(kind, name, suffix):
    if not SAFE_NAME.match(name) or name.startswith("."):
        raise HTTPException(400, "invalid report name")
    path = folder(kind) / (name + suffix)
    if not path.exists():
        raise HTTPException(404, "report not found")
    return path


def summary_of(data):
    found = {}
    for key in SUMMARY_KEYS:
        if key in data:
            found[key] = data[key]
    return found


# ---------------------------------------------------------------- funnel

PRODUCTION = ["clean", "scenes", "curate", "fetch", "evaluate", "graphics", "assemble", "thumb"]


def step(step_id, name, state, detail=""):
    """state: ok, warn, running, error or pending."""
    return {"id": step_id, "nome": name, "status": state, "detalhe": detail}


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def demand_step(cache):
    reports = sorted((cache / "audience").glob("*.json"))
    if not reports:
        return step("demand", "Demanda", "pending", "./dark audience")
    data = read_json(reports[-1]) or {}
    return step("demand", "Demanda", "ok", data.get("niche", reports[-1].stem))


def ideas_step(cache, channel):
    reports = sorted((cache / "ideas").glob(channel + "-*.json"))
    if not reports:
        return step("ideas", "Ideias", "pending", "./dark ideas --channel " + channel)
    data = read_json(reports[-1]) or {}
    return step("ideas", "Ideias", "ok", str(data.get("unique", "")) + " ideias")


def research_step(script):
    sources = len(script.get("fontes") or [])
    if not sources:
        return step("research", "Pesquisa", "pending", "./dark research")
    return step("research", "Pesquisa", "ok", str(sources) + " fontes")


def factcheck_step(cache, script):
    origin = script.get("origem") or ""
    report = read_json(cache / "factcheck" / (Path(origin).stem + ".json")) if origin else None
    if report is None:
        return step("factcheck", "Checagem de fatos", "pending", "./dark factcheck")
    blocking = report.get("blocking", 0)
    if blocking:
        return step("factcheck", "Checagem de fatos", "warn", str(blocking) + " sem apoio")
    return step("factcheck", "Checagem de fatos", "ok", "tudo com apoio")


def policy_step(cache, ep):
    report = read_json(cache / "policy" / (ep + ".json"))
    if report is None:
        return step("policy", "Diretrizes", "pending", "./dark policy " + ep)
    summary = report.get("summary") or {}
    serious = summary.get("high", 0) + summary.get("medium", 0)
    if serious:
        return step("policy", "Diretrizes", "warn", str(serious) + " avisos")
    return step("policy", "Diretrizes", "ok", str(summary.get("low", 0)) + " leves")


def production_step(stages):
    done = 0
    running = False
    failed = False
    for name in PRODUCTION:
        current = (stages.get(name) or {}).get("status")
        if current == "ok":
            done += 1
        elif current == "running":
            running = True
        elif current in ("error", "aborted"):
            failed = True
    if running:
        state = "running"
    elif failed:
        state = "error"
    elif done == len(PRODUCTION):
        state = "ok"
    elif done:
        state = "warn"
    else:
        state = "pending"
    return step("production", "Produção", state, f"{done}/{len(PRODUCTION)} etapas")


def funnel_steps(ep, folder, cache, final_ready):
    script = read_json(folder / "roteiro.json") or {}
    channel = script.get("canal") or ep.partition("-")[0]
    steps = [demand_step(cache), ideas_step(cache, channel), research_step(script),
             step("script", "Roteiro", "ok" if script else "pending", script.get("titulo", "")),
             factcheck_step(cache, script), policy_step(cache, ep),
             production_step(status.stages(folder))]
    if final_ready and steps[-1]["status"] == "pending":
        steps[-1] = step("production", "Produção", "ok", "sem registro de etapas")
    steps.append(step("final", "Vídeo final", "ok" if final_ready else "pending"))
    return steps


@router.get("/funnel/{ep}")
def funnel(ep: str):
    from esteira.web import app as panel

    folder = folder_ep(ep)
    if not folder.is_dir():
        raise HTTPException(404, "episode not found")
    return funnel_steps(ep, folder, CACHE, panel.final_of_ep(folder).exists())


@router.get("/{kind}")
def list_reports(kind: str):
    reports = []
    base = folder(kind)
    if not base.exists():
        return reports
    for path in sorted(base.glob("*.json"), key=lambda p: -p.stat().st_mtime):
        try:
            data = json.loads(path.read_text())
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        modified = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
        reports.append({"name": path.stem, "modified": modified, **summary_of(data)})
    return reports


@router.get("/{kind}/{name}")
def get_report(kind: str, name: str):
    return json.loads(report_path(kind, name, ".json").read_text())


@router.get("/{kind}/{name}/text", response_class=PlainTextResponse)
def get_report_text(kind: str, name: str):
    return report_path(kind, name, ".md").read_text()
