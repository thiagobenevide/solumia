"""Study of reference .blend projects: how professional scenes, characters and animations are
built, distilled into a knowledge digest for the local LLM (no paid AI involved).

`./dark blend-study <folder> [--limit N]`: each .blend goes through `blend_inspect.py` in its own
Blender (smallest first, `--disable-autoexec`: downloaded files never run their scripts; a file
whose size does not fit in the free memory waits for a later run), the JSON reports land in
`DATA/blend_study/reports/`, and `knowledge.md` aggregates them: render and color practice, light
and camera rigs, rig conventions, deformation, physics, animation key density, shading and the
problems that keep recurring.

The reports hold structure only (counts, types, settings, naming conventions); the digest never
names a file, object or character, so it can feed prompts without carrying the references.
"""
import hashlib
import json
import subprocess
from pathlib import Path

from esteira.project import DATA

FOLDER = DATA / "blend_study"
REPORTS = FOLDER / "reports"
INDEX = FOLDER / "index.json"
KNOWLEDGE = FOLDER / "knowledge.md"
INSPECTOR = Path(__file__).with_name("blend_inspect.py")
MEMORY_FACTOR = 2.5  # RAM a .blend needs once loaded, per byte on disk (meshes and images)
TIMEOUT = 1800
RESERVE = 4 * 1024**3  # free RAM left to the desktop while a file is open


def available_memory():
    """Bytes of free memory (MemAvailable)."""
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return 0


def key_of(path):
    """Report id: the file's size and name (copies of one file share it)."""
    stat = path.stat()
    return hashlib.sha1(f"{path.name}:{stat.st_size}".encode()).hexdigest()[:16]


def load_index():
    if INDEX.exists():
        return json.loads(INDEX.read_text())
    return {}


def blend_files(folder):
    found = []
    for path in Path(folder).expanduser().rglob("*.blend"):
        found.append(path)
    found.sort(key=lambda path: path.stat().st_size)
    return found


def inspect(path, report):
    from esteira import scene3d
    command = [str(scene3d.BLENDER), "-b", "--factory-startup", "--disable-autoexec",
               str(path), "-P", str(INSPECTOR), "--", str(report)]
    scene3d.run_blender_command(command, timeout=TIMEOUT).check_returncode()


def study(folder, limit=0):
    """Inspects the files not yet reported; returns (done, skipped for memory, failed)."""
    REPORTS.mkdir(parents=True, exist_ok=True)
    index = load_index()
    done = 0
    waiting = 0
    failed = 0
    for path in blend_files(folder):
        key = key_of(path)
        report = REPORTS / f"{key}.json"
        if report.exists():
            continue
        if path.stat().st_size * MEMORY_FACTOR + RESERVE > available_memory():
            waiting += 1
            continue
        try:
            inspect(path, report)
        except (subprocess.SubprocessError, OSError) as error:
            print(f"  ! {path.name}: {str(error)[:160]}")
            failed += 1
            continue
        index[key] = str(path)
        INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=1))
        done += 1
        print(f"  {done}: {path.stat().st_size / 1e9:.1f} GB inspected")
        if limit and done >= limit:
            break
    write_knowledge()
    return done, waiting, failed


# ---------------------------------------------------------------- digest

def reports():
    found = []
    for path in sorted(REPORTS.glob("*.json")):
        found.append(json.loads(path.read_text()))
    return found


def tally(values):
    counts = {}
    for value in values:
        counts[str(value)] = counts.get(str(value), 0) + 1
    ordered = sorted(counts.items(), key=lambda pair: -pair[1])
    parts = []
    for value, count in ordered[:6]:
        parts.append(f"{value} ({count})")
    return ", ".join(parts) or "-"


def merge(histograms):
    total = {}
    for counts in histograms:
        for key, count in counts.items():
            total[key] = total.get(key, 0) + count
    ordered = sorted(total.items(), key=lambda pair: -pair[1])
    parts = []
    for key, count in ordered[:12]:
        parts.append(f"{key} {count}")
    return ", ".join(parts) or "-"


def middle(values):
    clean = []
    for value in values:
        if isinstance(value, (int, float)):
            clean.append(value)
    if not clean:
        return "-"
    clean.sort()
    return f"{clean[len(clean) // 2]:g} (range {clean[0]:g}-{clean[-1]:g}, n={len(clean)})"


def render_lines(found):
    engines, sizes, rates, views, samples, blur, exposure = [], [], [], [], [], [], []
    for item in found:
        for scene in item["scenes"]:
            render = scene["render"]
            engines.append(render["engine"])
            sizes.append(f"{render['resolution'][0]}x{render['resolution'][1]}")
            rates.append(render["fps"])
            views.append(f"{render['view_transform']}/{render['look']}")
            samples.append(render.get("samples"))
            blur.append(render["motion_blur"])
            exposure.append(render["exposure"])
    return ["## Render and color",
            f"- engine: {tally(engines)}", f"- resolution: {tally(sizes)}",
            f"- fps: {tally(rates)}", f"- view transform/look: {tally(views)}",
            f"- samples: {middle(samples)}", f"- motion blur: {tally(blur)}",
            f"- exposure: {middle(exposure)}"]


def light_lines(found):
    types, area, kinds = [], [], {}
    lens, dof, animated, cameras = [], 0, 0, 0
    hdri, strength = [], []
    for item in found:
        types.append(item["lights"]["types"])
        area.append(item["lights"]["area_size_m"].get("median"))
        for kind, values in item["lights"]["energy"].items():
            kinds.setdefault(kind, []).append(values.get("median"))
        lens.append(item["cameras"]["lens_mm"].get("median"))
        dof += item["cameras"]["with_dof"]
        animated += item["cameras"]["animated"]
        cameras += item["cameras"]["lens_mm"].get("count", 0)
        for scene in item["scenes"]:
            hdri.append(scene["world"].get("hdri"))
            strength.append(scene["world"].get("strength"))
    lines = ["## Lights, world and cameras", f"- light types: {merge(types)}",
             f"- area light size (m): {middle(area)}"]
    for kind, values in kinds.items():
        lines.append(f"- {kind} energy (W, median per file): {middle(values)}")
    lines.extend([f"- world uses an HDRI: {tally(hdri)}; strength {middle(strength)}",
                  f"- camera lens (mm): {middle(lens)}",
                  f"- cameras with depth of field: {dof} of {cameras}; animated: {animated}"])
    return lines


def character_lines(found):
    bones, deform, sides, families, constraints, drivers = [], [], [], [], [], []
    keys, physics, modifiers, subsurf, hair = [], [], [], [], 0
    for item in found:
        for rig in item["armatures"]:
            bones.append(rig["bones"])
            deform.append(rig["deform_bones"])
            sides.append(rig["side_naming"])
            families.extend(rig["families"])
            constraints.append(rig["constraints"])
            drivers.append(rig["drivers"])
        meshes = item["meshes"]
        keys.append(meshes["shape_keys"].get("max"))
        physics.append(meshes["physics"])
        modifiers.append(meshes["modifiers"])
        subsurf.append(meshes["subsurf_render_levels"])
        hair += meshes["hair_systems"]
    return ["## Characters and deformation",
            f"- bones per armature: {middle(bones)}; deforming: {middle(deform)}",
            f"- side naming: {tally(sides)}; rig families: {tally(families)}",
            f"- bone constraints: {merge(constraints)}",
            f"- drivers per armature: {middle(drivers)}",
            f"- most shape keys in a mesh: {middle(keys)}",
            f"- modifiers: {merge(modifiers)}",
            f"- subdivision render levels: {merge(subsurf)}",
            f"- physics: {merge(physics)}; hair systems: {hair}"]


def animation_lines(found):
    frames, density, interpolation, nla, fps = [], [], [], [], []
    for item in found:
        animation = item["animation"]
        frames.append(animation["frames"].get("median"))
        density.append(animation["keys_per_curve_per_frame"].get("median"))
        interpolation.append(animation["interpolation"])
        nla.append(animation["nla_tracks"])
        for scene in item["scenes"]:
            fps.append(scene["render"]["fps"])
    return ["## Animation",
            f"- action length (frames): {middle(frames)}",
            f"- keys per curve per frame (1 = baked every frame): {middle(density)}",
            f"- interpolation: {merge(interpolation)}",
            f"- NLA tracks per file: {middle(nla)}"]


def shading_lines(found):
    nodes, per_material, skin, normal, images, packed, missing = [], [], 0, 0, 0, 0, 0
    for item in found:
        nodes.append(item["materials"]["node_types"])
        per_material.append(item["materials"]["nodes_per_material"])
        skin += item["materials"]["subsurface_skin"]
        normal += item["materials"]["normal_maps"]
        images += item["images"]["images"]
        packed += item["images"]["packed"]
        missing += item["images"]["missing_files"]
    return ["## Shading",
            f"- nodes per material: {middle(per_material)}",
            f"- node types: {merge(nodes)}",
            f"- Principled with subsurface (skin): {skin}; normal maps: {normal}",
            f"- images: {images} (packed {packed}, missing {missing})"]


def problem_lines(found):
    problems = []
    for item in found:
        problems.append(item["problems"])
    return ["## Recurring problems (to avoid in our scenes)", f"- {merge(problems)}"]


def write_knowledge():
    found = reports()
    if not found:
        return None
    versions = []
    sizes = []
    for item in found:
        versions.append(item["blender_version"])
        sizes.append(item["file_mb"])
    lines = ["# What the reference Blender projects do", "",
             f"{len(found)} projects (Blender {tally(versions)}; size MB {middle(sizes)}).",
             "Structure only: counts and settings, no names.", ""]
    for section in (render_lines, light_lines, character_lines, animation_lines,
                    shading_lines, problem_lines):
        lines.extend(section(found))
        lines.append("")
    FOLDER.mkdir(parents=True, exist_ok=True)
    KNOWLEDGE.write_text("\n".join(lines))
    return KNOWLEDGE
