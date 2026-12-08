"""Spoken commands in the narration: "IA, monta um astronauta andando na Lua".

Phase 9 of docs/research/ROADMAP.md (papers in docs/research/narration-to-animation):
- RealityTalk: spoken keywords trigger visuals at the moment they are said;
- ScratchThat: a command mixed into speech is found and taken out of what is kept;
- LAVE / ExpressEdit: the request in plain language becomes a typed edit action (local LLM here).

Flow (same place as the clapper, `cuts.clean`):
1. `find(words)`: "IA" opening a sentence + an imperative verb, up to the sentence end (no LLM);
2. `cut_out(spans, words, commands)`: the command words leave the edit, like a clapper marker;
3. `./dark commands <ep>`: the local LLM reads each command (`interpret`) and the anchor (words said
   right after the command) gives the time in the edited narration (`anchor_time`).
Saved in `<ep>/commands.json`.
"""
import json
import re
from pathlib import Path

from pydantic import BaseModel, Field

from esteira import cuts as C

WAKE = ("ia", "iai", "ya", "iah")  # how Whisper writes "IA" (norm drops dots and accents)
VERBS = ("faz", "faca", "monta", "monte", "coloca", "coloque", "poe", "bota", "mostra", "mostre",
         "gera", "gere", "cria", "crie", "adiciona", "adicione", "desenha", "anima", "anime",
         "insere", "insira", "troca", "troque", "aparece", "segura", "deixa")  # no accents
NOT = ("nao", "nunca", "nem")
START_PAUSE = 0.5  # a wake word after this much silence opens a command even mid-sentence
VERB_REACH = 3  # the verb comes at most this many words after the wake word ("IA, agora monta...")
MAX_WORDS = 40
END_PAUSE = 0.8  # seconds of silence that end a command without a period
ANCHOR_WORDS = 6
KINDS = ("scene3d", "hand_overlay", "broll", "graphic", "unknown")
HOTWORDS = "IA, monta. IA, coloca."
DEFAULT_SECONDS = 8.0  # a 3D insert lasts this long when no duration was said


class Command(BaseModel):
    kind: str = Field(description="|".join(KINDS))
    brief: str = Field("", description="what to show, in English, for scene3d/broll/graphic")
    left_hand: str = Field("", description="object or logo on the presenter's left hand")
    right_hand: str = Field("", description="object or logo on the presenter's right hand")
    seconds: float = Field(0.0, ge=0, le=90, description="duration asked for, 0 if not said")


def tokens(words):
    """Normalized tokens and the index of the word each came from."""
    found = []
    for index, word in enumerate(words):
        for piece in re.split(r"[-\s]+", word["p"]):
            token = C.norm(piece)
            if token:
                found.append((token, index))
    return found


def sentence_end(word):
    return word["p"].rstrip().endswith((".", "!", "?"))


def command_end(words, start):
    """Index after the last word of the command: end of sentence, long pause or MAX_WORDS."""
    last = min(len(words), start + MAX_WORDS)
    for index in range(start, last):
        if sentence_end(words[index]):
            return index + 1
        if index + 1 < len(words) and words[index + 1]["ini"] - words[index]["fim"] >= END_PAUSE:
            return index + 1
    return last


def opens_sentence(words, index):
    if index == 0 or sentence_end(words[index - 1]):
        return True
    return words[index]["ini"] - words[index - 1]["fim"] >= START_PAUSE


def is_wake(words, found, position):
    """"IA" opening a sentence, followed within VERB_REACH words by an imperative verb (no "não"
    before it): "Uma IA não monta nada" is narration, "IA, monta um foguete" is a command."""
    if found[position][0] not in WAKE or not opens_sentence(words, found[position][1]):
        return False
    for step in range(1, VERB_REACH + 1):
        if position + step >= len(found):
            return False
        token = found[position + step][0]
        if token in NOT:
            return False
        if token in VERBS:
            return True
    return False


def find(words):
    """[{i0, i1, start, end, text}]: word range of each spoken command (raw recording times)."""
    found = tokens(words)
    commands = []
    position = 0
    while position < len(found):
        if not is_wake(words, found, position):
            position += 1
            continue
        first = found[position][1]
        stop = command_end(words, first)
        text = " ".join(word["p"] for word in words[first:stop]).strip()
        commands.append({"i0": first, "i1": stop, "start": words[first]["ini"],
                         "end": words[stop - 1]["fim"], "text": text,
                         "anchor": anchor_text(words, stop)})
        while position < len(found) and found[position][1] < stop:
            position += 1
    return commands


def anchor_text(words, stop):
    """The words said right after the command: they locate it again in the edited narration."""
    following = []
    for word in words[stop:stop + ANCHOR_WORDS]:
        following.append(word["p"])
    return " ".join(following).strip()


def piece(span, words, first, last, keep):
    part = dict(span)
    part.update(i=first, j=last, ini=words[first]["ini"], fim=words[last - 1]["fim"],
                texto=" ".join(word["p"] for word in words[first:last]))
    if not keep:
        part.update(manter=False, tipo="comando", por="comando", confianca=1.0,
                    motivo="comando falado para a IA")
    return part


def cut_out(spans, words, commands):
    """Splits the spans so every command's words are not kept (in place order, returns the list)."""
    result = []
    for span in spans:
        cuts = []
        for command in commands:
            if command["i0"] < span["j"] and span["i"] < command["i1"]:
                cuts.append((max(span["i"], command["i0"]), min(span["j"], command["i1"])))
        if not cuts:
            result.append(span)
            continue
        cursor = span["i"]
        for first, last in sorted(cuts):
            if cursor < first:
                result.append(piece(span, words, cursor, first, True))
            result.append(piece(span, words, first, last, False))
            cursor = last
        if cursor < span["j"]:
            result.append(piece(span, words, cursor, span["j"], True))
    return result


def anchor_time(anchor, words):
    """Start time, in the edited narration, of the first word of `anchor` (None if not found)."""
    wanted = []
    for piece_text in anchor.split():
        token = C.norm(piece_text)
        if token:
            wanted.append(token)
    if not wanted:
        return None
    found = tokens(words)
    size = min(len(wanted), 4)
    for position in range(len(found) - size + 1):
        window = []
        for offset in range(size):
            window.append(found[position + offset][0])
        if window == wanted[:size]:
            return words[found[position][1]]["ini"]
    return None


def interpret(text):
    from esteira.ai import local
    request = local.prompt("voice_command", comando=text)
    return local.ask(request, Command, max_tokens=300, operation="voice_command")


def save(project, commands):
    project.path_of("commands.json").write_text(json.dumps(commands, ensure_ascii=False, indent=1))


def load(project):
    path = project.folder_path / "commands.json"
    if not path.exists():
        return []
    return json.loads(path.read_text())


def resolve(project):
    """Interprets the commands not read yet and places them on the edited narration's clock."""
    commands = load(project)
    edited = []
    if project.path_of("transcricao.json").exists():
        edited = project.load_json("transcricao.json")["palavras"]
    for command in commands:
        if "action" not in command:
            command["action"] = interpret(command["text"]).model_dump()
        command["at"] = anchor_time(command["anchor"], edited) if edited else None
    save(project, commands)
    return commands


def describe(command):
    action = command.get("action") or {}
    at = command.get("at")
    when = f"{at:7.2f}s" if at is not None else "   ?    "
    detail = action.get("brief") or ""
    if action.get("kind") == "hand_overlay":
        left = action.get("left_hand") or "-"
        detail = f"left: {left} · right: {action.get('right_hand') or '-'}"
    return f"  {when}  {action.get('kind', '?'):12} {detail}   « {command['text']} »"


def render(project, commands):
    """Makes what each command asked for with the generators that already exist: footage for
    B-roll (the studio places it), 3D scenes; graphics are chosen by the studio's direction."""
    from esteira import research, scene3d
    prepare_media(project)
    commands = load(project)
    edited = []
    if project.path_of("transcricao.json").exists():
        edited = project.load_json("transcricao.json")["palavras"]
    for command in commands:
        action = command.get("action") or {}
        if action.get("kind") != "scene3d" or command.get("video"):
            continue
        seconds = action.get("seconds") or DEFAULT_SECONDS
        spoken = narration_over(edited, command.get("at"), seconds)
        scene3d.build(action["brief"], render=True, seconds=seconds, words=spoken)
        folder = scene3d.OUTPUT / research.slug(action["brief"])
        command["video"] = str(folder / "scene.mp4")
        save(project, commands)


def narration_over(words, at, seconds):
    """The edited narration said while a 3D insert plays, timed from the insert's start (9.4)."""
    if at is None:
        return []
    found = []
    for word in words:
        if at <= word["ini"] < at + seconds:
            found.append({"p": word["p"], "ini": round(word["ini"] - at, 3),
                          "fim": round(min(word["fim"], at + seconds) - at, 3)})
    return found


# ------------------------------------------------------- studio: B-roll and graphics by voice

SPAN = {"broll": 5.0, "graphic": 6.0, "scene3d": DEFAULT_SECONDS}  # seconds shown if none was said
MEDIA_ID = 900  # media files of voice requests: midia/cena_9NN.*


def windows(commands, kind, clock=None):
    """[(start, end, command)] of the placed commands of `kind`; `clock` maps the edited narration's
    time to the studio cut's (identity without a cut)."""
    found = []
    for command in commands:
        action = command.get("action") or {}
        if action.get("kind") != kind or command.get("at") is None:
            continue
        start = command["at"]
        end = start + (action.get("seconds") or SPAN[kind])
        if clock:
            start, end = clock(start), clock(end)
        found.append((start, end, command))
    return found


def media_scene(index, command):
    brief = command["action"]["brief"]
    return {"id": MEDIA_ID + index, "busca_en": brief, "chave_en": brief, "texto": brief,
            "alternativas": []}


def prepare_media(project):
    """Finds and prepares the footage each B-roll command asked for (archive first, then the
    banks), with the same search and moment choice as the curation."""
    from esteira import media
    cfg = project.cfg
    commands = load(project)
    folder = project.path_of("midia")
    folder.mkdir(exist_ok=True)
    width, height, fps = cfg["video"]["largura"], cfg["video"]["altura"], cfg["video"]["fps"]
    for index, (start, end, command) in enumerate(windows(commands, "broll")):
        if command.get("media") and (project.folder_path / command["media"]).exists():
            continue
        scene = media_scene(index, command)
        found = None
        for kind in ("video", "foto"):
            cands = media.sort(media._candidates(scene, kind, cfg["midia"]["provedores"],
                                                 project.env, cfg["midia"]["idioma_busca"]),
                               media.key_of_scene(scene))
            for cand in cands[:4]:
                found = media._prepare(cand, scene, folder, width, height, fps, end - start,
                                       scene["busca_en"])
                if found:
                    break
            if found:
                break
        if found:
            command["media"] = str(found.relative_to(project.folder_path))
            print(f"  B-roll by voice at {start:.1f}s: {command['action']['brief']} → {found.name}")
        else:
            print(f"  ! no footage for: {command['action']['brief']}")
    save(project, commands)
    return commands


def overlay(items, forced):
    """Media timeline with the voice requests on top: what they overlap is cut around them."""
    result = []
    for item in items:
        pieces = [(item["ini"], item["fim"])]
        for request in forced:
            kept = []
            for first, last in pieces:
                if request["fim"] <= first or request["ini"] >= last:
                    kept.append((first, last))
                    continue
                if request["ini"] - first > 0.05:
                    kept.append((first, request["ini"]))
                if last - request["fim"] > 0.05:
                    kept.append((request["fim"], last))
            pieces = kept
        for first, last in pieces:
            part = dict(item)
            part.update(ini=first, fim=last)
            result.append(part)
    result.extend(forced)
    result.sort(key=lambda entry: entry["ini"])
    return result


def media_windows(commands, clock=None):
    """Voice requests that fill the media layer: B-roll footage and rendered 3D scenes."""
    return windows(commands, "broll", clock) + windows(commands, "scene3d", clock)


def request_file(project, command):
    """(file, name in the studio assets) of a media request; (None, None) if not made yet."""
    if command["action"]["kind"] == "scene3d":
        if not command.get("video"):
            return None, None
        file = Path(command["video"])
        name = f"scene3d_{file.parent.name}{file.suffix}"  # every render is called scene.mp4
    else:
        if not command.get("media"):
            return None, None
        file = project.folder_path / command["media"]
        name = file.name
    if not file.is_file():
        return None, None
    return file, name


def media_items(project, clock, link, destination):
    """Media-layer items of the voice B-roll and 3D scenes (studio clock), flagged `voz` so the
    presenter layout always shows them; a 3D scene plays as rendered, without a zoom."""
    forced = []
    for start, end, command in media_windows(load(project), clock):
        file, name = request_file(project, command)
        if file is None:
            continue
        link(file, destination / "midia" / name)
        kind = "video" if file.suffix == ".mp4" else "imagem"
        move = "zoom_in"
        if command["action"]["kind"] == "scene3d":
            move = "parado"  # a rendered shot already has its camera move
        forced.append({"ini": round(start, 3), "fim": round(end, 3),
                       "src": f"assets/midia/{name}", "tipo": kind, "mov": move, "voz": True})
    return forced


def steer_moments(moments, commands, clock):
    """Graphic requests steer the direction: the moment where the request was said is read with
    the request's words, must get a piece, and moments under a voice B-roll stay media."""
    graphics = windows(commands, "graphic", clock)
    brolls = media_windows(commands, clock)
    for moment in moments:
        for start, end, _ in brolls:
            if moment["ini"] < end and moment["fim"] > start:
                moment["voz"] = "broll"
        for start, end, command in graphics:
            if moment["ini"] - 0.5 <= start <= moment["fim"]:
                spoken_text = re.sub(r"^\s*\S+[,.]?\s*", "", command["text"])  # drops "IA,"
                moment["texto"] = f"{spoken_text} {moment['texto']}"
                moment["voz"] = "graphic"
                moment["fim"] = max(moment["fim"], end)
