"""Ready-made 3D asset library for the scene agent: Poly Haven (CC0) textures, HDRIs and models,
plus NASA 3D, Khronos samples and Smithsonian 3D (CC0) models (scene3d_sources.py).

Papers (docs/research/animation-3d): Holodeck retrieves assets from a big library by embedding
similarity instead of generating them; Make-it-Real and MaPa have the model name a material in
words and pick it from a ready PBR library. So the LLM writes "texture": "rusty metal" or
"asset": "wooden crate", and this module finds the closest library item and downloads only that.

`./dark scene3d-assets sync` caches the catalog (names, categories, tags) in
`DATA/assets3d/catalog.json`; files land in `DATA/assets3d/<kind>/<slug>/` on first use (1k).
"""
import json
import urllib.parse
import urllib.request
from pathlib import Path

from esteira.ai import embeddings
from esteira.project import DATA

FOLDER = DATA / "assets3d"
CATALOG = FOLDER / "catalog.json"
API = "https://api.polyhaven.com"
AGENT = {"User-Agent": "solumia-scene3d"}
KINDS = {"texture": "textures", "hdri": "hdris", "model": "models"}
# EmbeddingGemma query×asset similarity below this is "no good match" (calibrated 2026-12-07:
# right picks scored 0.51-0.61 for textures and models, 0.41-0.42 for HDRIs, whose names say less).
MATCH = {"texture": 0.45, "model": 0.45, "hdri": 0.38}
MAPS = {"diff": "Diffuse", "rough": "Rough", "nor": "nor_gl", "disp": "Displacement"}
TEXTURE_SIZE = "2k"  # full HD close-ups need more than 1k


def get_json(url):
    request = urllib.request.Request(url, headers=AGENT)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def download(url, target):
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers=AGENT)
    with urllib.request.urlopen(request, timeout=120) as response:
        target.write_bytes(response.read())
    return target


def describe(slug, info):
    words = [info.get("name", slug)]
    words.extend(info.get("categories", []))
    words.extend(info.get("tags", []))
    return ", ".join(words)


def sync():
    """Catalog of every kind: {kind: [{slug, text}]}; returns how many assets it lists."""
    catalog = {}
    total = 0
    for kind, api_type in KINDS.items():
        items = []
        for slug, info in get_json(f"{API}/assets?t={api_type}").items():
            items.append({"slug": slug, "text": describe(slug, info)})
        catalog[kind] = items
        total += len(items)
    try:
        nasa = nasa_models()
    except (OSError, ValueError, KeyError) as error:
        print(f"  ! NASA 3D catalog not listed: {error}")
        nasa = []
    catalog["model"].extend(nasa)
    catalog["model"].extend(extra_models())
    total += len(nasa) + len(EXTRA_MODELS)
    from esteira import scene3d_sources
    try:
        museum = scene3d_sources.smithsonian_models()
    except (OSError, ValueError, KeyError) as error:
        print(f"  ! Smithsonian 3D catalog not listed: {error}")
        museum = []
    catalog["model"].extend(museum)
    total += len(museum)
    FOLDER.mkdir(parents=True, exist_ok=True)
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False))
    return total


def fetch_extra(slug):
    from esteira import scene3d_packs
    relative = slug.split(":", 1)[1]
    target = download(f"{KHRONOS}/{urllib.parse.quote(relative)}", FOLDER / "khronos" / relative)
    for item in EXTRA_MODELS:
        if item["slug"] == slug:
            scene3d_packs.add_credit(target, item["credit"])
    return str(target)


def extra_models():
    items = []
    for item in EXTRA_MODELS:
        items.append({"slug": item["slug"], "text": item["text"]})
    return items


def nasa_models():
    """NASA 3D Resources (public domain): every .glb as a catalog item, slug `nasa:<path>`."""
    tree = get_json(NASA_TREE)["tree"]
    items = []
    seen = set()
    for entry in tree:
        path = entry["path"]
        if not path.startswith("3D Models/") or not path.lower().endswith(".glb"):
            continue
        relative = path[len("3D Models/"):]
        name = relative.split("/")[0]
        if name in seen:
            continue
        seen.add(name)
        items.append({"slug": NASA_PREFIX + relative,
                      "text": f"{name}, NASA spacecraft, satellite, space hardware"})
    return items


def nasa_catalog():
    """NASA items of the model catalog; adds them once to a catalog synced before they existed."""
    catalog = load_catalog()
    found = []
    for item in catalog.get("model", []):
        if item["slug"].startswith(NASA_PREFIX):
            found.append(item)
    if found:
        return found
    found = nasa_models()
    catalog.setdefault("model", []).extend(found)
    catalog["model"].extend(extra_models())
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False))
    return found


def load_catalog():
    if not CATALOG.exists():
        sync()
    return json.loads(CATALOG.read_text())


def lexical_score(query, text):
    words = set(query.lower().split())
    found = 0
    for word in words:
        if word in text.lower():
            found += 1
    return found / max(1, len(words))


def catalog_vectors(kind, items):
    """Embeddings of the catalog texts, computed once per sync and kept next to the catalog."""
    path = FOLDER / f"vectors_{kind}.json"
    if path.exists() and path.stat().st_mtime >= CATALOG.stat().st_mtime:
        return json.loads(path.read_text())
    texts = []
    for item in items:
        texts.append(item["text"])
    vectors = embeddings.vectors(texts)
    if vectors:
        path.write_text(json.dumps(vectors))
    return vectors


def search(query, kind, top=1):
    """Closest catalog items for a description: [(score, slug)], best first."""
    items = load_catalog().get(kind, [])
    if not items or not query.strip():
        return []
    scored = []
    if embeddings.available():
        vectors = catalog_vectors(kind, items)
        wanted = embeddings.vectors([query], prefix=embeddings.QUERY)
        if vectors and wanted:
            for item, vector in zip(items, vectors, strict=True):
                scored.append((embeddings.cosine(wanted[0], vector), item["slug"]))
    if not scored:
        for item in items:
            scored.append((lexical_score(query, item["text"]), item["slug"]))
    scored.sort(key=lambda pair: -pair[0])
    return scored[:top]


def fetch_texture(slug):
    """{diff, rough, nor, disp}: local paths of the PBR maps (TEXTURE_SIZE)."""
    files = get_json(f"{API}/files/{slug}")
    maps = {}
    for short, key in MAPS.items():
        entry = files.get(key, {}).get(TEXTURE_SIZE, {}).get("jpg")
        if entry:
            target = FOLDER / "texture" / slug / entry["url"].rsplit("/", 1)[-1]
            maps[short] = str(download(entry["url"], target))
    return maps


def fetch_hdri(slug):
    entry = get_json(f"{API}/files/{slug}")["hdri"]["4k"]["hdr"]  # seen as the background
    target = FOLDER / "hdri" / slug / entry["url"].rsplit("/", 1)[-1]
    return str(download(entry["url"], target))


def fetch_model(slug):
    """Local path of the 1k glTF, with the textures it includes next to it (NASA models: the
    self-contained .glb)."""
    if slug.startswith("khronos:"):
        return fetch_extra(slug)
    if slug.startswith(("si:", "sketchfab:")):
        from esteira import scene3d_sources
        if slug.startswith("si:"):
            return scene3d_sources.fetch_smithsonian(slug)
        return scene3d_sources.fetch_sketchfab(slug)
    if slug.startswith(NASA_PREFIX):
        relative = slug[len(NASA_PREFIX):]
        url = f"{NASA}/{urllib.parse.quote(relative)}"
        return str(download(url, FOLDER / "nasa" / relative))
    entry = get_json(f"{API}/files/{slug}")["gltf"]["1k"]["gltf"]
    folder = FOLDER / "model" / slug
    for relative, include in entry.get("include", {}).items():
        download(include["url"], folder / relative)
    return str(download(entry["url"], folder / entry["url"].rsplit("/", 1)[-1]))


FETCH = {"texture": fetch_texture, "hdri": fetch_hdri, "model": fetch_model}


def resolve(query, kind):
    """(slug, local files) of the best library match, or (None, None) when nothing is close."""
    found = search(query, kind)
    if not found or (embeddings.available() and found[0][0] < MATCH[kind]):
        if kind == "model":  # nothing close in the library: Sketchfab, when the user has a token
            from esteira import scene3d_sources
            return scene3d_sources.sketchfab_resolve(query)
        return None, None
    slug = found[0][1]
    return slug, FETCH[kind](slug)


NASA = "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/3D%20Models"
NASA_TREE = "https://api.github.com/repos/nasa/NASA-3D-Resources/git/trees/master?recursive=1"
NASA_PREFIX = "nasa:"
KHRONOS = "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/Models"
EXTRA_MODELS = [  # open models outside Poly Haven and NASA: slug, catalog text, credit
    {"slug": "khronos:CarConcept/glTF-Binary/CarConcept.glb",
     "text": "car, automobile, new car, sports car, sedan, vehicle, dealership",
     "credit": "Car Concept by Eric Chadwick, Darmstadt Graphics Group (CC BY 4.0)"},
]


def build_rig():
    """NASA's Astronaut.glb (public domain) → rigged astronaut_rig.blend (scene3d_rig.py)."""

    from esteira import scene3d
    folder = FOLDER / "nasa"
    source = download(f"{NASA}/Astronaut/Astronaut.glb", folder / "Astronaut.glb")
    output = folder / "astronaut_rig.blend"
    script = Path(__file__).with_name("scene3d_rig.py")
    command = [str(scene3d.BLENDER), "-b", "--factory-startup", "-P", str(script), "--",
               str(source), str(output)]
    scene3d.run_blender_command(command).check_returncode()
    return output
