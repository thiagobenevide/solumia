"""Read-only view of the 3D animations made by Blender (`./dark scene3d`), for the app.

Each animation is a folder `cache/scene3d/<slug>/` (`scene.json`, `check_NN.png`, `scene.mp4`,
`credits.txt`). The stages are inferred from those files only: this route never runs Blender.
"""

import json
from datetime import datetime
from pathlib import Path

from esteira.core import trace
from esteira.project import CACHE
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter(prefix="/api/v1/scene3d", tags=["scene3d"])

OUTPUT = CACHE / "scene3d"
FILE_TYPES = {
    ".png": "image/png",
    ".mp4": "video/mp4",
    ".txt": "text/plain",
    ".json": "application/json",
}
LIBRARY_KINDS = ("asset", "model")


def step(step_id, name, state, detail=""):
    return {"id": step_id, "nome": name, "status": state, "detalhe": detail}


def read_scene(folder):
    try:
        return json.loads((folder / "scene.json").read_text())
    except (OSError, ValueError):
        return {}


def checks_of(folder):
    names = []
    for path in sorted(folder.glob("check_*.png")):
        names.append(path.name)
    return names


def library_objects(objects):
    count = 0
    for thing in objects:
        if thing.get("kind") in LIBRARY_KINDS or thing.get("material", {}).get("texture"):
            count += 1
    return count


def stages_of(folder, scene):
    """The Blender path of one animation: brief → storyboard → shots → timeline → assets →
    visual check → Cycles render → Foley and credits."""
    shots = scene.get("shots", [])
    objects = scene.get("objects", [])
    actions = scene.get("actions", [])
    claims = scene.get("claims", [])
    checks = checks_of(folder)
    video = (folder / "scene.mp4").is_file()
    credits = (folder / "credits.txt").is_file()
    planned = "ok" if scene else "pending"
    brief_detail = f"{len(claims)} fatos citados" if claims else "brief livre"
    steps = [
        step("brief", "Brief & fatos", planned, brief_detail),
        step("storyboard", "Storyboard & elenco", planned, f"{len(objects)} objetos"),
        step("shots", "Planos de câmera", planned, f"{len(shots)} planos"),
        step(
            "timeline",
            "Ações & tempos",
            planned,
            f"{len(actions)} ações • {scene.get('duration', 0):g} s",
        ),
        step(
            "assets",
            "Assets & materiais",
            "ok" if (folder / "scene.runner.json").is_file() else planned,
            f"{library_objects(objects)} da biblioteca",
        ),
        step(
            "check",
            "Checagem visual",
            "ok" if checks else "pending",
            f"{len(checks)} quadros" if checks else "sem quadros",
        ),
        step(
            "render",
            "Render Cycles",
            "ok" if video else "pending",
            "scene.mp4" if video else "aguardando",
        ),
        step(
            "sound",
            "Foley & créditos",
            "ok" if video else "pending",
            "créditos CC BY" if credits else ("som aplicado" if video else "aguardando"),
        ),
    ]
    return steps


def shot_view(shot):
    kinds = []
    for action in shot.get("actions", []):
        kinds.append(action.get("kind", ""))
    return {
        "beat": shot.get("beat", ""),
        "subject": shot.get("subject", ""),
        "start": shot.get("start", 0),
        "seconds": shot.get("seconds", 0),
        "framing": shot.get("framing", ""),
        "angle": shot.get("angle", ""),
        "move": shot.get("move", ""),
        "captions": shot.get("captions", []),
        "actions": kinds,
    }


def summary(folder):
    scene = read_scene(folder)
    stamp = datetime.fromtimestamp(folder.stat().st_mtime).isoformat(timespec="seconds")
    return {
        "slug": folder.name,
        "title": scene.get("title", folder.name),
        "duration": scene.get("duration", 0),
        "shots": len(scene.get("shots", [])),
        "objects": len(scene.get("objects", [])),
        "checks": len(checks_of(folder)),
        "video": (folder / "scene.mp4").is_file(),
        "updated": stamp,
        "stages": stages_of(folder, scene),
    }


def folder_of(slug):
    folder = OUTPUT / Path(slug).name
    if slug != folder.name or not folder.is_dir():
        raise HTTPException(404, "animação não encontrada")
    return folder


@router.get("")
def list_scenes():
    if not OUTPUT.is_dir():
        return []
    items = []
    for folder in OUTPUT.iterdir():
        if folder.is_dir():
            items.append(summary(folder))
    items.sort(key=lambda item: item["updated"], reverse=True)
    return items


def live_view(state):
    call = state.get("call") or {}
    params = call.get("params") or {}
    return {
        "pid": state.get("pid"),
        "node": state.get("node"),
        "detail": state.get("detail", ""),
        "since": state.get("since"),
        "progress": state.get("progress"),
        "tasks": state.get("tasks", {}),
        "call": {
            "name": call.get("name", ""),
            "model": call.get("model", ""),
            "engine": call.get("engine", ""),
            "schema": params.get("schema_name", ""),
            "partial": call.get("partial", ""),
            "tokens": call.get("tokens", 0),
            "start": call.get("start"),
        }
        if call
        else None,
    }


@router.get("/live")
def live(node: str = "scene3d"):
    """What the processes in node `node` are building right now (`cache/live/<pid>.json` of
    `core/trace`): the LLM answer arrives token by token in `call.partial`.
    `fabrica` = motion pieces."""
    states = []
    if not trace.DIR.is_dir():
        return states
    for path in trace.DIR.glob("*.json"):
        if ".ext-" in path.name:
            continue
        try:
            state = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if str(state.get("node") or "").startswith(node):
            states.append(live_view(state))
    return states


@router.get("/{slug}")
def get_scene(slug: str):
    folder = folder_of(slug)
    scene = read_scene(folder)
    detail = summary(folder)
    shots = []
    for shot in scene.get("shots", []):
        shots.append(shot_view(shot))
    cast = []
    for thing in scene.get("objects", []):
        cast.append(
            {
                "id": thing.get("id", ""),
                "kind": thing.get("kind", ""),
                "text": thing.get("text", ""),
            }
        )
    detail.update(
        {
            "shot_list": shots,
            "cast": cast,
            "check_files": checks_of(folder),
            "lighting": scene.get("lighting", "auto"),
            "ground": scene.get("ground", "none"),
            "environment": scene.get("environment", ""),
            "must_show": scene.get("must_show", []),
            "claims": scene.get("claims", []),
        }
    )
    return detail


@router.get("/{slug}/files/{name}")
def scene_file(slug: str, name: str):
    folder = folder_of(slug)
    path = folder / Path(name).name
    media_type = FILE_TYPES.get(path.suffix)
    if name != path.name or media_type is None or not path.is_file():
        raise HTTPException(404, "arquivo não encontrado")
    return FileResponse(path, media_type=media_type)
