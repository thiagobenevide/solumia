"""3D explainer animations rendered by Blender (Phase 8 of docs/research/ROADMAP.md).

`./dark scene3d "<what the animation must show>" [--seconds 60] [--pack <research slug>] [--render]`

Grounded in the papers of docs/research/animation-3d:
- Two-level planning (Anim-Director, VideoDirectorGPT): a storyboard first (cast of objects kept
  for the whole video, shots with a beat and a length), then the details of each shot. The cast is
  declared once, so the same astronaut and planet appear in every shot (entity consistency).
- Shot language instead of coordinates (Cutscene Agent): a shot says framing (wide, medium, close,
  detail), angle and camera move; the runner computes the camera from the subject's size. Objects
  can be placed relative to an anchor ("front of astro, 2 m") instead of absolute positions.
- Authoritative timing (Cutscene Agent, Multi-Track Timeline Control): actions are written relative
  to their shot; Python computes the global timeline and clamps what overflows, so the model never
  does time arithmetic. Actions are verbs on tracks (struggle, go_limp, leak, drift...).
- Library assets (SceneCraft, Holodeck, Make-it-Real, MaPa): prefabs (astronaut, earth, moon,
  station) and Poly Haven textures, HDRIs and models found by description (`scene3d_assets`).
- Critic loop (SceneCraft, BlenderAlchemy, Cutscene Agent): one still per shot is checked by the
  vision model against the shot's beat; only failing shots are planned again.
- Grounding: every factual beat cites a fact of the research pack (`facts[].id`).
Output in `cache/scene3d/<slug>/`: `scene.json`, `check_NN.png`, `scene.mp4`.
Blender: `BLENDER` env var or `~/development/blender/blender` (4.5 LTS portable).
"""
import fcntl
import json
import os
import shutil
import subprocess
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from esteira import research
from esteira.ai import local
from esteira.core import trace
from esteira.project import CACHE

OUTPUT = CACHE / "scene3d"
RUNNER = Path(__file__).with_name("scene3d_runner.py")
BLENDER = Path(os.environ.get("BLENDER", str(Path.home() / "development/blender/blender")))
BLENDER_MEMORY_MAX = os.environ.get("BLENDER_MEMORY_MAX", "24G")  # of 31 GB: desktop keeps the rest
ROUNDS = 3
SHOT_SECONDS = 7.5  # average shot length used to size the storyboard
CHECK_BATCH = 6  # stills per vision call
Vector = list[float]
PLANETS = ("sun", "mercury", "venus", "earth", "moon", "mars", "jupiter", "saturn", "uranus",
           "neptune")
PREFABS = ("astronaut", "person", "station", *PLANETS, "wafer", "die", "chip", "transistor",
           "house", "stock_screen", "room", "phone", "car_key", "card", "cash", "document",
           "icon", "map")
HOUSE_TEXTURES = {"wall": "red_brick", "roof": "clay_roof_tiles", "door": "wood_planks",
                  "trim": "white_plaster_02"}  # Poly Haven slugs
CHARACTERS = ("astronaut", "person")
PLANET_RADIUS = (5.0, 1000.0)  # meters: shown radius, big enough for a curved horizon
PLANET_GAP = 0.04  # the surface sits this share of the radius below the first object (horizon)
SURFACE_WORDS = ("walk", "surface", "ground", "stand", "footprint", "step", "regolith",  # beats may
                 "caminha", "anda", "superfície", "chão", "pisa", "pegada", "solo")  # come in pt-BR
SPACE_WORDS = ("spacewalk", "orbit", "floating", "drifts", "station",
               "caminhada espacial", "órbita", "flutua", "estação")
FLOATING_ACTIONS = ("float", "drift")
SKY_DISTANCE = 8.0  # from a surface, a planet sits this many radii away, behind the cast
SKY_HEIGHT = 1.1  # and this many radii up: a disc just above the horizon
SPREAD = ("right", "left", "behind")  # sides for objects the model left piled at the origin
BODY_ACTIONS = ("walk", "struggle", "go_limp", "leak", "tear", "look_at")
GROUNDS = ("none", "moon", "earth")
GROUND_TEXTURE = {"moon": "moon surface regolith grey dust", "earth": "rocky grey sand ground"}
EARTH_SURFACES = (  # words of the environment → Poly Haven texture of the ground (slug)
    (("city", "street", "urban", "road", "parking", "dealership", "avenue"), "asphalt_02"),
    (("sidewalk", "plaza", "square", "downtown"), "concrete_pavement_02"),
    (("office", "showroom", "bank", "store", "shop", "mall", "interior"), "marble_tiles"),
    (("park", "meadow", "garden", "field", "farm", "lawn", "suburb"), "leafy_grass"),
)
GROUND_ROCKS = ("rock_07", "rock_09", "boulder_01")  # Poly Haven models scattered on a surface
SUIT_TEXTURE = "rough linen fabric"  # weave detail for the astronaut's suit (planned color stays)


class Material(BaseModel):
    color: Vector = Field(default=[0.8, 0.8, 0.8], min_length=3, max_length=3)
    metallic: float = Field(default=0.0, ge=0, le=1)
    roughness: float = Field(default=0.5, ge=0, le=1)
    emission: float = Field(default=0.0, ge=0, le=50)
    alpha: float = Field(default=1.0, ge=0, le=1)
    texture: str = Field(default="", max_length=60)
    finish: Literal["", "fabric", "plastic", "brushed_metal", "polished_metal", "gold", "glass",
                    "rubber", "rock", "paint"] = ""  # a named shader the engine builds


class Thing(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,30}$")
    kind: Literal["sphere", "cube", "cylinder", "cone", "torus", "plane", "text", "asset",
                  "model", "astronaut", "person", "station", "sun", "mercury", "venus", "earth",
                  "moon", "mars", "jupiter", "saturn", "uranus", "neptune", "wafer", "die", "chip",
                  "transistor", "house", "stock_screen", "room", "phone", "car_key", "card",
                  "cash", "document", "icon", "map"]
    text: str = Field(default="", max_length=80)
    asset: str = Field(default="", max_length=200)
    parent: str = ""
    hold: Literal["", "left", "right", "either"] = ""  # parent character's hand; either = free one
    near: str = ""
    side: Literal["center", "front", "behind", "left", "right", "above", "below"] = "center"
    distance: float = Field(default=2.0, ge=0, le=500)
    location: Vector = Field(default=[0, 0, 0], min_length=3, max_length=3)
    rotation: Vector = Field(default=[0, 0, 0], min_length=3, max_length=3)
    scale: Vector = Field(default=[1, 1, 1], min_length=3, max_length=3)
    material: Material = Material()


class Light(BaseModel):
    kind: Literal["sun", "point", "area", "spot"] = "sun"
    location: Vector = Field(default=[4, -4, 6], min_length=3, max_length=3)
    energy: float = Field(default=3.0, ge=0, le=5000)
    color: Vector = Field(default=[1, 1, 1], min_length=3, max_length=3)


class Camera(BaseModel):
    location: Vector = Field(default=[0, -8, 2], min_length=3, max_length=3)
    look_at: str = ""
    lens: float = Field(default=50, ge=10, le=200)


class Key(BaseModel):
    target: str
    time: float = Field(ge=0)
    property: Literal["location", "rotation", "scale", "visible", "color", "emission"]
    value: list[float] = Field(min_length=1, max_length=3)


class Claim(BaseModel):
    text: str = Field(max_length=200)
    fact: int = Field(ge=0)


class Action(BaseModel):
    target: str
    kind: Literal["float", "drift", "spin", "walk", "struggle", "go_limp", "leak", "tear",
                  "fade_in", "fade_out", "pulse", "hand_over", "look_at"]
    start: float = Field(default=0, ge=0)
    end: float = Field(default=1, ge=0)
    strength: float = Field(default=1.0, ge=0.1, le=3)
    direction: Vector | None = Field(default=None, min_length=3, max_length=3)
    at: Vector | None = Field(default=None, min_length=3, max_length=3)
    to: str = ""  # hand_over: the receiving character; look_at: the object looked at
    cue: str = ""  # a narration word: the action starts when it is said (Phase 9.4)
    hand: Literal["", "left", "right"] = ""  # hand_over: receiving hand ("" = the free one)


class ShotBeat(BaseModel):
    beat: str = Field(max_length=220)
    seconds: float = Field(default=SHOT_SECONDS, ge=2, le=15)
    subject: str
    fact: int = Field(default=-1, ge=-1)


class Storyboard(BaseModel):
    title: str = Field(max_length=120)
    background: Vector = Field(default=[0.0, 0.0, 0.0], min_length=3, max_length=3)
    stars: bool = False
    environment: str = Field(default="", max_length=60)
    ground: Literal["none", "moon", "earth"] = "none"
    lighting: Literal["auto", "studio_soft", "golden_hour", "midday", "overcast", "night",
                      "blue_hour", "dramatic_rim"] = "auto"  # a named light rig (Phase 11.2)
    terrain: Literal["auto", "flat", "rolling", "cratered", "rocky"] = "auto"  # ground shape (11.4)
    objects: list[Thing] = Field(min_length=1, max_length=20)
    lights: list[Light] = Field(default=[Light()], max_length=6)
    shots: list[ShotBeat] = Field(min_length=1, max_length=12)


class ShotPlan(BaseModel):
    framing: Literal["wide", "medium", "close", "detail"] = "medium"
    angle: Literal["front", "three_quarter", "side", "high", "low"] = "front"
    move: Literal["static", "push_in", "pull_out", "orbit"] = "static"
    captions: list[str] = Field(default=[], max_length=2)
    actions: list[Action] = Field(default=[], max_length=8)


class Shot(ShotBeat, ShotPlan):
    start: float = 0.0


class Scene(BaseModel):
    title: str = Field(max_length=120)
    duration: float = Field(default=8.0, ge=1, le=120)
    background: Vector = Field(default=[0.0, 0.0, 0.0], min_length=3, max_length=3)
    stars: bool = False
    environment: str = Field(default="", max_length=60)
    ground: Literal["none", "moon", "earth"] = "none"
    lighting: Literal["auto", "studio_soft", "golden_hour", "midday", "overcast", "night",
                      "blue_hour", "dramatic_rim"] = "auto"  # a named light rig (Phase 11.2)
    terrain: Literal["auto", "flat", "rolling", "cratered", "rocky"] = "auto"  # ground shape (11.4)
    objects: list[Thing] = Field(min_length=1, max_length=40)
    lights: list[Light] = Field(default=[Light()], max_length=6)
    camera: Camera = Camera()
    keys: list[Key] = Field(default=[], max_length=120)
    shots: list[Shot] = Field(default=[], max_length=12)
    actions: list[Action] = Field(default=[], max_length=120)
    must_show: list[str] = Field(min_length=1, max_length=12)
    reference: dict = Field(default_factory=dict)  # technical look of a reference construction
    claims: list[Claim] = Field(default=[], max_length=12)


class Check(BaseModel):
    shown: list[bool]
    issues: list[str] = Field(max_length=12)


# ---------------------------------------------------------------- deterministic validation

def object_problems(objects):
    found = []
    ids = set()
    for thing in objects:
        if thing.id in ids:
            found.append(f"duplicate object id {thing.id}")
        ids.add(thing.id)
        if thing.kind == "text" and not thing.text:
            found.append(f"text object {thing.id} has no text")
        if thing.kind == "asset" and not Path(thing.asset).expanduser().exists():
            found.append(f"asset of {thing.id} not found: {thing.asset}")
        if thing.kind == "model" and not thing.asset:
            found.append(f"model {thing.id} needs a description in asset")
    kinds = {}
    for thing in objects:
        kinds[thing.id] = thing.kind
    for thing in objects:
        if thing.parent and thing.parent not in ids:
            found.append(f"{thing.id}: parent {thing.parent} does not exist")
        elif thing.hold and kinds.get(thing.parent) not in CHARACTERS:
            found.append(f"{thing.id}: only an astronaut or a person can hold it (parent)")
        if thing.near and thing.near not in ids:
            found.append(f"{thing.id}: near {thing.near} does not exist")
    return found, ids


def action_problems(actions, kinds, where):
    found = []
    for action in actions:
        if action.target not in kinds:
            found.append(f"{where}: action {action.kind} targets unknown object {action.target}")
        elif action.kind in BODY_ACTIONS and kinds[action.target] not in CHARACTERS:
            found.append(f"{where}: {action.kind} only works on an astronaut or a person")
        if action.kind == "hand_over" and kinds.get(action.to) not in CHARACTERS:
            found.append(f"{where}: hand_over needs \"to\": the character who receives it")
        if action.kind == "look_at" and action.to not in kinds:
            found.append(f"{where}: look_at needs \"to\": the id of the object looked at")
        if action.end <= action.start:
            found.append(f"{where}: action {action.kind} ends before it starts")
    return found


def problems(scene, facts):
    """Reference and grounding errors that the schema alone cannot catch."""
    found, ids = object_problems(scene.objects)
    kinds = {}
    for thing in scene.objects:
        kinds[thing.id] = thing.kind
    for key in scene.keys:
        if key.target not in ids:
            found.append(f"keyframe targets unknown object {key.target}")
        if key.time > scene.duration:
            found.append(f"keyframe at {key.time}s after the end ({scene.duration}s)")
    if scene.camera.look_at and scene.camera.look_at not in ids:
        found.append(f"camera looks at unknown object {scene.camera.look_at}")
    fact_ids = set()
    for fact in facts:
        fact_ids.add(fact["id"])
    for number, shot in enumerate(scene.shots):
        if shot.subject not in ids:
            found.append(f"shot {number}: subject {shot.subject} does not exist")
        if shot.fact >= 0 and shot.fact not in fact_ids:
            found.append(f"shot {number}: beat cites fact {shot.fact}, which is not in the pack")
        found.extend(action_problems(shot.actions, kinds, f"shot {number}"))
    for claim in scene.claims:
        if claim.fact not in fact_ids:
            found.append(f"visual claim without a source fact: {claim.text}")
    return found


def shot_of(error):
    """Index of the shot an error is about, or None for scene-wide errors."""
    if error.startswith("shot "):
        number = error.split(":")[0].split()[1]
        if number.isdigit():
            return int(number)
    return None


# ---------------------------------------------------------------- timeline (authoritative)

def timeline(shots):
    """Shots with their global start, and every action on the global clock, clamped to its shot:
    the model writes times relative to the shot and never adds them up."""
    placed = []
    actions = []
    clock = 0.0
    for shot in shots:
        current = shot.model_copy(update={"start": round(clock, 3)})
        placed.append(current)
        for action in shot.actions:
            start = min(action.start, shot.seconds - 0.1)
            end = max(start + 0.1, min(action.end, shot.seconds))
            actions.append(action.model_copy(update={"start": round(clock + start, 3),
                                                     "end": round(clock + end, 3)}))
        clock += shot.seconds
    return placed, actions, round(clock, 3)


NEXT_FRAMING = {"wide": "medium", "medium": "wide", "close": "medium", "detail": "medium"}
NEXT_ANGLE = {"side": "three_quarter", "three_quarter": "front", "front": "three_quarter",
              "high": "three_quarter", "low": "three_quarter"}


def vary_shots(plans):
    """Film editing rule: two consecutive shots of the same size from the same side read as a
    jump cut; the second changes size and angle (in place, returns the list)."""
    for before, plan in zip(plans, plans[1:], strict=False):
        if plan.framing == before.framing and plan.angle == before.angle:
            plan.framing = NEXT_FRAMING[plan.framing]
            plan.angle = NEXT_ANGLE[plan.angle]
    return plans


def assemble(story, plans, words=None):
    vary_shots(plans)
    shots = []
    for beat, plan in zip(story.shots, plans, strict=True):
        shots.append(Shot(**beat.model_dump(), **plan.model_dump()))
    placed, actions, total = timeline(shots)
    actions = grounded(story, actions)
    actions = cue_actions(actions, placed, words or [])
    must_show = []
    for beat in story.shots[:12]:
        must_show.append(beat.beat)
    return Scene(title=story.title, duration=max(1.0, total), background=story.background,
                 stars=story.stars, environment=story.environment, ground=story.ground,
                 lighting=story.lighting, terrain=story.terrain, objects=story.objects,
                 lights=story.lights, shots=placed, actions=actions, must_show=must_show)


# ---------------------------------------------------------------- planning

def facts_text(facts):
    lines = []
    for fact in facts:
        lines.append(str(fact["id"]) + ". " + fact["achado"])
    return "\n".join(lines) or "(no facts: the scene may only show neutral, non-factual visuals)"


def choose_hands(story):
    """`hold: either` takes the character's free hand, the right one first (most people are
    right-handed); a third object in the same hands stays on the right."""
    busy = set()
    for thing in story.objects:
        if thing.hold in ("left", "right"):
            busy.add((thing.parent, thing.hold))
    for thing in story.objects:
        if thing.hold != "either":
            continue
        thing.hold = "right"
        if (thing.parent, "right") in busy and (thing.parent, "left") not in busy:
            thing.hold = "left"
        busy.add((thing.parent, thing.hold))


def normalize(story):
    """Deterministic guards (Cutscene Agent's bounding volumes): the model's intent is kept, its
    numeric mistakes are not. `kind: asset, asset: astronaut` means the prefab; a description in
    `asset` means a library model; planets get a frameable radius and go below the first object;
    objects piled at the origin are spread around it."""
    for thing in story.objects:
        name = thing.asset.strip().lower()
        if thing.kind == "asset" and name in PREFABS:
            thing.kind = name
            thing.asset = ""
        elif thing.kind == "asset" and name and not Path(name).expanduser().exists():
            thing.kind = "model"
    infer_ground(story)
    drop_ground_planet(story)
    choose_hands(story)
    rooms = []
    others = []
    for thing in story.objects:
        if thing.kind == "room":
            rooms.append(thing)
        else:
            others.append(thing)
    story.objects = others + rooms  # the set encloses the cast at the origin; it never leads
    first = story.objects[0].id
    spread = 0
    for thing in story.objects[1:]:
        if thing.kind == "room":
            thing.near = ""
            thing.location = [0.0, 0.0, 0.0]
        elif thing.kind in PLANETS and story.ground != "none":
            size = min(PLANET_RADIUS[1], max(PLANET_RADIUS[0], max(thing.scale)))
            thing.scale = [size, size, size]
            thing.near = ""
            thing.location = [0.0, size * SKY_DISTANCE, size * SKY_HEIGHT]  # in the sky, behind
        elif thing.kind in PLANETS:
            size = min(PLANET_RADIUS[1], max(PLANET_RADIUS[0], max(thing.scale)))
            thing.scale = [size, size, size]
            thing.near = thing.near or first
            thing.side = "below"
            thing.distance = size * (1 + PLANET_GAP)  # counted to the planet's center
        elif not thing.near and not thing.parent and not any(thing.location):
            thing.near = first
            thing.side = SPREAD[spread % len(SPREAD)]
            thing.distance = 3.0
            spread += 1
    return story


def infer_ground(story):
    """"Walks on the Moon" written as a character next to a huge `moon` sphere: the Moon becomes
    the ground (the sphere goes, other planets move to the sky), unless the beats are in space."""
    if story.ground != "none":
        return
    kinds = set()
    for thing in story.objects:
        kinds.add(thing.kind)
    if "moon" not in kinds or not kinds & set(CHARACTERS):
        return
    beats = ""
    for beat in story.shots:
        beats += " " + beat.beat.lower()
    if mentions(beats, SPACE_WORDS):
        return
    if mentions(beats, SURFACE_WORDS):
        story.ground = "moon"


def mentions(text, words):
    return any(word in text for word in words)


def grounded(story, actions):
    """On a ground, characters walk and stand: floating moves are dropped for them."""
    if story.ground == "none":
        return actions
    characters = set()
    for thing in story.objects:
        if thing.kind in CHARACTERS:
            characters.add(thing.id)
    kept = []
    for action in actions:
        if action.target in characters and action.kind in FLOATING_ACTIONS:
            continue
        kept.append(action)
    return kept


def drop_ground_planet(story):
    """On the Moon's ground, a "moon" object is the ground itself: it goes, and the cast is
    reordered so a character (not a planet) comes first (the ground and placement center on it)."""
    kept = []
    for thing in story.objects:
        if not (thing.kind == story.ground and thing.kind in PLANETS):
            kept.append(thing)
    if not kept:
        return
    removed = set()
    for thing in story.objects:
        if thing not in kept:
            removed.add(thing.id)
    planets = []
    others = []
    for thing in kept:
        if thing.kind in PLANETS:
            planets.append(thing)
        else:
            others.append(thing)
    story.objects = others + planets if kept[0].kind in PLANETS and others else kept
    for thing in story.objects:
        if thing.near in removed:
            thing.near = ""
    for beat in story.shots:
        if beat.subject in removed:
            beat.subject = story.objects[0].id


def fit_length(story, seconds):
    """Authoritative length: shot lengths are rescaled so the video lasts what was asked."""
    total = 0.0
    for beat in story.shots:
        total += beat.seconds
    factor = seconds / total if total else 1.0
    for beat in story.shots:
        beat.seconds = round(min(15.0, max(2.0, beat.seconds * factor)), 2)
    return story


def cast_text(story):
    lines = []
    for thing in story.objects:
        lines.append(f"- {thing.id}: {thing.kind} {thing.text or thing.asset}".rstrip())
    return "\n".join(lines)


def storyboard(brief, facts, seconds, feedback="", words=None):
    shots = max(1, min(12, round(seconds / SHOT_SECONDS)))
    text = local.prompt("scene3d_story", pedido=brief, fatos=facts_text(facts), segundos=seconds,
                        planos=shots, correcoes=feedback or "(first draft)",
                        narracao=narration_text(words, 0.0, seconds))
    story = local.ask(text, Storyboard, max_tokens=6000, operation="scene3d")
    return normalize(story) if story is not None else None


def plan_shot(story, index, facts, feedback="", words=None):
    beats = []
    for number, beat in enumerate(story.shots):
        marker = ">>" if number == index else "  "
        beats.append(f"{marker} {number}. ({beat.seconds:g}s, subject {beat.subject}) {beat.beat}")
    shot = story.shots[index]
    text = local.prompt("scene3d_shot", titulo=story.title, elenco=cast_text(story),
                        planos="\n".join(beats), numero=index, segundos=shot.seconds,
                        sujeito=shot.subject, fatos=facts_text(facts),
                        correcoes=feedback or "(first draft)",
                        narracao=narration_text(words, shot_start(story, index),
                                                shot_start(story, index) + shot.seconds))
    plan = local.ask(text, ShotPlan, max_tokens=2500, operation="scene3d")
    return plan if plan is not None else ShotPlan()


def load_facts(pack):
    if not pack:
        return []
    path = research.OUTPUT / (pack + ".json")
    if not path.exists():
        raise SystemExit(f"research pack not found: {path}")
    return json.loads(path.read_text())["facts"]


# ---------------------------------------------------------------- library assets

def resolve_assets(data):
    """Adds local files to the runner's JSON: texture maps, model files and the HDRI. A failed
    lookup keeps the plain material (the scene still renders)."""
    from esteira import scene3d_assets, scene3d_packs, scene3d_sources

    scene3d_packs.ensure_for(data)  # downloads the packs this scene needs (once)
    missing = set()
    for thing in data["objects"]:
        if thing["kind"] in PLANETS:
            thing["photo"] = scene3d_packs.body_photo(thing["kind"])
        if thing["kind"] == "astronaut" and not thing["material"].get("texture"):
            thing["material"]["texture"] = SUIT_TEXTURE
        rig = scene3d_assets.FOLDER / "nasa" / "astronaut_rig.blend"
        if thing["kind"] == "house":
            thing["maps"] = house_maps(scene3d_assets)
        if thing["kind"] in ("icon", "map") and not graphic_file(thing):
            missing.add(thing["id"])
        if thing["kind"] == "room":
            from esteira import scene3d_rooms
            thing["room"] = scene3d_rooms.plan(thing["text"], scene3d_assets.fetch_model,
                                               lambda slug: texture_maps(scene3d_assets, slug))
        if thing["kind"] == "person":
            try:
                from esteira import scene3d_people
                thing["rig_file"] = str(scene3d_people.ensure(thing["text"]))
            except (OSError, subprocess.SubprocessError) as error:
                print(f"  ! person {thing['id']} not built (MPFB installed?): {error}")
        if thing["kind"] == "astronaut" and rig.exists():
            thing["rig_file"] = str(rig)  # NASA EMU suit, rigged (./dark scene3d-assets rig)
        texture = thing["material"].get("texture")
        try:
            if texture:
                thing["material"]["maps"] = scene3d_assets.resolve(texture, "texture")[1] or {}
            if thing["kind"] == "model":
                thing["asset_file"] = scene3d_assets.resolve(thing["asset"], "model")[1] or ""
        except OSError as error:
            print(f"  ! asset lookup failed for {thing['id']}: {error}")
        if thing["kind"] == "model" and not thing.get("asset_file"):
            missing.add(thing["id"])
    if data.get("stars") and data.get("environment"):
        try:
            data["sky_image"] = scene3d_sources.sky_for(data["environment"])
        except OSError as error:
            print(f"  ! deep-space photo not downloaded: {error}")
    if missing:
        print("  ! no library model for " + ", ".join(sorted(missing)) + ": left out")
        drop_objects(data, missing)
    ground = data.get("ground", "none")
    if ground in GROUND_TEXTURE:
        try:
            surface = ground_surface(ground, data.get("environment", ""))
            data["ground_maps"] = texture_maps(scene3d_assets, surface)
            rocks = []
            if surface in (GROUND_TEXTURE["moon"], GROUND_TEXTURE["earth"]):  # wild ground only
                for slug in GROUND_ROCKS:
                    rocks.append(str(scene3d_assets.fetch_model(slug)))
            data["ground_rocks"] = rocks
        except OSError as error:
            print(f"  ! ground texture lookup failed: {error}")
    if electronic_scene(data):  # product shot: softbox studio, dark backdrop
        data["environment"] = PRODUCT_STUDIO
        data["backdrop"] = PRODUCT_BACKDROP
    environment = data.get("environment")
    if environment and not data.get("stars"):
        try:
            data["environment_file"] = scene3d_assets.resolve(environment, "hdri")[1] or ""
        except OSError as error:
            print(f"  ! HDRI lookup failed: {error}")
    return data


def drop_objects(data, ids):
    """Removes objects (and what points at them) that cannot be rendered, instead of a stand-in
    cube in front of the camera."""
    kept = []
    for thing in data["objects"]:
        if thing["id"] not in ids:
            if thing.get("near") in ids:
                thing["near"] = ""
            if thing.get("parent") in ids:
                thing["parent"] = ""
            kept.append(thing)
    data["objects"] = kept
    actions = []
    for action in data.get("actions", []):
        if action["target"] not in ids:
            actions.append(action)
    data["actions"] = actions
    for shot in data.get("shots", []):
        kept_actions = []
        for action in shot["actions"]:
            if action["target"] not in ids:
                kept_actions.append(action)
        shot["actions"] = kept_actions
        if shot["subject"] in ids:
            shot["subject"] = kept[0]["id"]


# ---------------------------------------------------------------- reference construction

FREE_BRIEF = ("Invent an original, family-friendly short 3D scene of your own that fits the "
              "reference construction below, using only the ready assets.")


def load_reference(reference):
    """The blend_study report of a reference project: a .blend path or a report id."""
    from esteira import blend_study
    path = Path(reference).expanduser()
    key = blend_study.key_of(path) if path.suffix == ".blend" and path.exists() else reference
    report = blend_study.REPORTS / f"{key}.json"
    if not report.exists():
        raise SystemExit(f"no blend_study report for {reference}: run ./dark blend-study first")
    return json.loads(report.read_text())


def reference_look(report):
    """What the engine copies as is: lens, tone mapping, exposure, world strength."""
    look = {}
    scene = (report.get("scenes") or [{}])[0]
    render = scene.get("render") or {}
    world = scene.get("world") or {}
    lens = ((report.get("cameras") or {}).get("lens_mm") or {}).get("median")
    if lens:
        look["lens"] = lens
    for key in ("view_transform", "look", "exposure"):
        if render.get(key) is not None:
            look[key] = render[key]
    if world.get("strength") is not None:
        look["world_strength"] = world["strength"]
    return look


def reference_text(report):
    """The construction told to the local LLM (structure only: no names, no content)."""
    scene = (report.get("scenes") or [{}])[0]
    render = scene.get("render") or {}
    world = scene.get("world") or {}
    cameras = report.get("cameras") or {}
    lights = report.get("lights") or {}
    lines = ["REFERENCE CONSTRUCTION (a professional project's technique: match its mood, light",
             "and camera, never its subject):"]
    lines.append(f"- render: {render.get('engine', '?')}, tone {render.get('view_transform')}"
                 f" {render.get('look')}, exposure {render.get('exposure')}")
    lines.append(f"- world: HDRI {world.get('hdri')}, strength {world.get('strength')}")
    lens = (cameras.get("lens_mm") or {}).get("median")
    lines.append(f"- camera: {lens} mm lens, depth of field on {cameras.get('with_dof', 0)}"
                 f" camera(s), animated {cameras.get('animated', 0)}")
    parts = []
    energy = lights.get("energy") or {}
    for kind, count in (lights.get("types") or {}).items():
        median = (energy.get(kind) or {}).get("median")
        parts.append(f"{count} {kind.lower()} (median {median} W)")
    lines.append("- lights: " + (", ".join(parts) or "none"))
    lines.append("Pick the \"lighting\" preset and framings that best match this construction.")
    return "\n".join(lines)


# ---------------------------------------------------------------- narration timing (9.4)

PAUSE = 0.35  # seconds of silence that end a spoken phrase
MIN_SHOT = 2.0


def phrase_ends(words):
    """Times where a spoken phrase ends: punctuation or a pause before the next word."""
    ends = []
    for index, word in enumerate(words):
        last = index == len(words) - 1
        punctuated = word["p"].rstrip()[-1:] in ".,;:!?"
        paused = not last and words[index + 1]["ini"] - word["fim"] >= PAUSE
        if punctuated or paused or last:
            ends.append(word["fim"])
    return ends


def nearest_end(ends, target, low, high):
    best = None
    for end in ends:
        if low <= end <= high and (best is None or abs(end - target) < abs(best - target)):
            best = end
    return best


def fit_to_narration(story, words, seconds):
    """Data Player: a shot changes when a spoken phrase ends; each cut moves to the phrase end
    nearest to it (shots keep at least MIN_SHOT seconds), the last shot ends with the video."""
    if not words or len(story.shots) < 2:
        return story
    ends = phrase_ends(words)
    cuts = []
    clock = 0.0
    previous = 0.0
    remaining = len(story.shots) - 1
    for beat in story.shots[:-1]:
        clock += beat.seconds
        remaining -= 1
        high = seconds - MIN_SHOT * (remaining + 1)
        cut = nearest_end(ends, clock, previous + MIN_SHOT, high)
        if cut is None:
            cut = min(max(clock, previous + MIN_SHOT), high)
        cuts.append(cut)
        previous = cut
    start = 0.0
    for beat, cut in zip(story.shots, cuts + [seconds], strict=True):
        beat.seconds = round(cut - start, 2)
        start = cut
    return story


def shot_start(story, index):
    start = 0.0
    for beat in story.shots[:index]:
        start += beat.seconds
    return start


def narration_text(words, start, end):
    """The narration inside [start, end) as `seconds: phrase` lines, seconds from `start`."""
    if not words:
        return "(none)"
    lines = []
    phrase = []
    phrase_start = None
    ends = set(phrase_ends(words))
    for word in words:
        if word["ini"] < start or word["ini"] >= end:
            continue
        if phrase_start is None:
            phrase_start = word["ini"] - start
        phrase.append(word["p"])
        if word["fim"] in ends:
            lines.append(f"{phrase_start:.1f}s: {' '.join(phrase)}")
            phrase = []
            phrase_start = None
    if phrase:
        lines.append(f"{phrase_start:.1f}s: {' '.join(phrase)}")
    return "\n".join(lines) or "(no words in this span)"


def plain(word):
    """Lowercase, no accents, no punctuation: how a cue is matched to a spoken word."""
    decomposed = unicodedata.normalize("NFD", word.lower())
    letters = []
    for char in decomposed:
        if char.isalnum():
            letters.append(char)
    return "".join(letters)


def cue_time(cue, words, start, end):
    """Start time of the first word inside [start, end) that is the cue (or begins with it)."""
    wanted = plain(cue)
    if not wanted:
        return None
    for word in words:
        if start <= word["ini"] < end and plain(word["p"]).startswith(wanted):
            return word["ini"]
    return None


def cue_actions(actions, shots, words):
    """An action with a cue starts when its word is said inside its shot and keeps its length
    (clamped to the shot); without a match it keeps the model's time."""
    if not words:
        return actions
    timed = []
    for action in actions:
        shot = None
        for candidate in shots:
            if candidate.start <= action.start < candidate.start + candidate.seconds:
                shot = candidate
        when = None
        if action.cue and shot is not None:
            when = cue_time(action.cue, words, shot.start, shot.start + shot.seconds)
        if when is None:
            timed.append(action)
            continue
        shot_end = shot.start + shot.seconds
        length = action.end - action.start
        start = min(when, shot_end - 0.1)
        end = min(shot_end, start + length)
        timed.append(action.model_copy(update={"start": round(start, 3), "end": round(end, 3)}))
    return timed


# ---------------------------------------------------------------- Blender

def blender_ready():
    return BLENDER.exists()


ELECTRONICS = ("wafer", "die", "chip", "transistor")
PRODUCT_STUDIO = "studio small lights"
PRODUCT_BACKDROP = [0.012, 0.014, 0.02]


def texture_maps(scene3d_assets, query):
    """Maps of a texture given by slug (no spaces) or by a description (library search)."""
    if " " not in query:
        return scene3d_assets.fetch_texture(query)
    return scene3d_assets.resolve(query, "texture")[1] or {}


def graphic_file(thing):
    """Local file of an icon (Iconify SVG for "text") or a map (Natural Earth countries)."""
    from esteira import scene3d_sources
    try:
        if thing["kind"] == "icon":
            path, brand = scene3d_sources.icon_svg(thing["text"] or thing["id"])
            thing["icon_file"] = path or ""
            if brand:
                thing["material"]["color"] = brand  # the brand's own color
            return thing["icon_file"]
        thing["map_file"] = scene3d_sources.countries_file()
        return thing["map_file"]
    except (OSError, ValueError) as error:
        print(f"  ! {thing['kind']} {thing['id']}: {error}")
        return ""


def house_maps(scene3d_assets):
    """PBR maps of each house part (walls, roof, door, trim) from the library."""
    maps = {}
    for role, query in HOUSE_TEXTURES.items():
        try:
            maps[role] = texture_maps(scene3d_assets, query)
        except OSError as error:
            print(f"  ! house texture {role}: {error}")
    return maps


def ground_surface(ground, environment):
    """Texture query of the ground: on Earth it follows the setting (asphalt in a city, tiles in
    a showroom, grass in a park); wild rocky sand otherwise."""
    if ground != "earth":
        return GROUND_TEXTURE[ground]
    words = environment.lower()
    for keys, surface in EARTH_SURFACES:
        for key in keys:
            if key in words:
                return surface
    return GROUND_TEXTURE["earth"]


def electronic_scene(data):
    if data.get("stars") or data.get("ground", "none") != "none":
        return False
    return any(thing["kind"] in ELECTRONICS for thing in data["objects"])


def used_files(value, found):
    """Every local file path inside the runner JSON (to credit what the video used)."""
    if isinstance(value, dict):
        for item in value.values():
            used_files(item, found)
    elif isinstance(value, list):
        for item in value:
            used_files(item, found)
    elif isinstance(value, str) and value.startswith("/"):
        found.append(value)
    return found


def write_credits(scene_file, folder):
    """credits.txt next to the video: attribution licenses (CC BY) of the assets it used."""
    from esteira import scene3d_packs
    lines = scene3d_packs.credits_for(used_files(json.loads(scene_file.read_text()), []))
    if lines:
        (folder / "credits.txt").write_text("\n".join(lines) + "\n")
        print(f"  credits: {folder / 'credits.txt'}")


def write_scene(scene, folder):
    path = folder / "scene.json"
    path.write_text(scene.model_dump_json(indent=1))
    runner_file = folder / "scene.runner.json"
    runner_file.write_text(json.dumps(resolve_assets(json.loads(path.read_text()))))
    return runner_file


def guarded(command):
    """Normal CPU priority (speed) with, when systemd is there, a hard RAM cap: past it the kernel
    kills Blender alone instead of the whole desktop freezing in swap."""
    prefix = []
    if shutil.which("systemd-run"):
        prefix = ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={BLENDER_MEMORY_MAX}",
                  "-p", "MemorySwapMax=0"]
    return prefix + list(command)


def run_blender_command(command, timeout=7200):
    """Runs Blender holding a machine-wide lock: a render takes several GB of RAM, so parallel
    jobs (CLI, worker queue, tests) wait in line instead of each opening its own Blender."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT / "blender.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return subprocess.run(guarded(command), capture_output=True, text=True, timeout=timeout)


def run_blender(scene_file, mode, output):
    command = [str(BLENDER), "-b", "--factory-startup", "-P", str(RUNNER), "--",
               str(scene_file), mode, str(output)]
    result = run_blender_command(command)
    if result.returncode:
        raise RuntimeError("blender failed: " + result.stderr[-1500:])


def check_batch(scene, numbers, folder):
    """Vision critic for some shots: {shot number: [issues]} (empty list = shot is fine)."""
    images = []
    items = []
    for position, number in enumerate(numbers):
        images.append(str(folder / f"check_{number:02d}.png"))
        items.append(f"{position}. {scene.shots[number].beat}")
    text = local.prompt("scene3d_check", titulo=scene.title, itens="\n".join(items))
    answer = local.ask(text, Check, model=local.VISION, images=images, max_tokens=900,
                       operation="scene3d")
    found = {}
    for number in numbers:
        found[number] = []
    if answer is None:
        found[numbers[0]].append("the vision model did not answer")
        return found
    for position, shown in enumerate(answer.shown[:len(numbers)]):
        if not shown:
            found[numbers[position]].append("not visible: " + scene.shots[numbers[position]].beat)
    for issue in answer.issues:
        found[numbers[issue_shot(issue, len(numbers))]].append(issue)
    return found


def issue_shot(issue, count):
    """The critic is asked to start each issue with the image number ("2: ...")."""
    head = issue.split(":")[0].strip().lstrip("#").split()[-1:] or ["0"]
    if head[0].isdigit() and int(head[0]) < count:
        return int(head[0])
    return 0


def check_shots(scene, folder):
    found = {}
    numbers = list(range(len(scene.shots)))
    for first in range(0, len(numbers), CHECK_BATCH):
        found.update(check_batch(scene, numbers[first:first + CHECK_BATCH], folder))
    return found


# ---------------------------------------------------------------- main loop

def repair_note(shot, errors):
    """Targeted repair (Cutscene Agent's validation subagents): the shot so far and its problems."""
    return ("Edit this shot (keep what works, change only what the problems need):\n"
            + shot.model_dump_json() + "\nProblems:\n- " + "\n- ".join(errors))


def first_storyboard(brief, facts, seconds, words=None):
    feedback = ""
    for _ in range(ROUNDS):
        story = storyboard(brief, facts, seconds, feedback, words)
        if story is None:
            feedback = "The previous answer was not valid JSON for the schema."
            continue
        errors, _ = object_problems(story.objects)
        scene = assemble(story, [ShotPlan()] * len(story.shots))
        for error in problems(scene, facts):
            if error not in errors:
                errors.append(error)
        if not errors:
            return story
        feedback = "Fix these problems:\n- " + "\n- ".join(errors)
    raise SystemExit("the local LLM could not produce a valid storyboard")


def per_shot(errors):
    by_shot = {}
    for error in errors:
        number = shot_of(error)
        by_shot.setdefault(number if number is not None else 0, []).append(error)
    return by_shot


def build(brief, pack="", render=False, seconds=8.0, words=None, reference=""):
    """`words`: the narration spoken over the animation ([{"p", "ini", "fim"}], seconds from its
    start): cuts fall on its phrase ends and each action can start on the word that triggers it."""
    facts = load_facts(pack)
    look = {}
    if reference:
        report = load_reference(reference)
        look = reference_look(report)
        brief = (brief or FREE_BRIEF) + "\n\n" + reference_text(report)
    folder = OUTPUT / research.slug(brief.splitlines()[0])
    folder.mkdir(parents=True, exist_ok=True)
    trace.step("scene3d", "storyboard")
    story = fit_length(first_storyboard(brief, facts, seconds, words), seconds)
    fit_to_narration(story, words or [], seconds)
    print(f"  storyboard: {len(story.shots)} shots, {len(story.objects)} objects")
    plans = []
    for index in range(len(story.shots)):
        trace.step("scene3d", f"shot {index + 1}/{len(story.shots)}")
        plans.append(plan_shot(story, index, facts, words=words))
    scene = assemble(story, plans, words)
    scene.reference = look
    for attempt in range(1, ROUNDS + 1):
        failing = per_shot(problems(scene, facts))
        if not failing and render and blender_ready():
            run_blender(write_scene(scene, folder), "stills", folder)
            for number, issues in check_shots(scene, folder).items():
                if issues:
                    failing[number] = issues
        if not failing:
            break
        print(f"  round {attempt}: {len(failing)} shot(s) to fix")
        for number, issues in sorted(failing.items()):
            print(f"    shot {number}: " + " | ".join(issues)[:220])
            if attempt < ROUNDS and number < len(plans):
                plans[number] = plan_shot(story, number, facts,
                                          repair_note(plans[number], issues), words)
        scene = assemble(story, plans, words)
        scene.reference = look
    scene_file = write_scene(scene, folder)
    if render and not blender_ready():
        print(f"  Blender not found at {BLENDER}: scene saved, render skipped")
    elif render:
        local.free_gpu()  # Cycles renders on the GPU: the LLM leaves the VRAM first
        run_blender(scene_file, "video", folder / "scene.mp4")
        from esteira import scene3d_sound  # Foley from the animation's contacts
        video = folder / "scene.mp4"
        if scene3d_sound.add_to_video(json.loads(scene_file.read_text()), video) is None:
            scene3d_sound.make_streamable(video)
        write_credits(scene_file, folder)
        print(f"  video: {folder / 'scene.mp4'} ({scene.duration:g}s)")
    print(f"  scene: {folder / 'scene.json'}")
    return scene
