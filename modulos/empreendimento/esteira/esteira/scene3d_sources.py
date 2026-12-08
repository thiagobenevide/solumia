"""Open sources beyond Poly Haven and NASA for the 3D scenes (no Blender here: lookups and
downloads; the runner gets local files).

- Smithsonian Open Access 3D (CC0): ~1,400 scanned artifacts, specimens and spacecraft, listed in
  the model catalog as `si:<glb url>` (Open Access API; key in SI_API_KEY, else DEMO_KEY).
- Sketchfab (CC BY / CC0 only): searched when the library has no close model; downloads need the
  user's token in SKETCHFAB_TOKEN, the credit goes to credits.txt.
- Iconify: 200K+ SVG icons (logos, tech, finance), only sets whose license allows use in a video;
  the runner extrudes them into 3D (kind "icon").
- ESA/Hubble and ESA/Webb (CC BY 4.0): famous deep-space photos as the sky behind space scenes.
- Natural Earth (public domain): country borders for map scenes (kind "map").

Paper (docs/research, asset-database): Open-Universe Indoor Scene Generation retrieves each object
from an uncurated database by text embeddings and fixes orientation and scale afterwards, the way
this library feeds `scene3d_assets.search`.
"""
import json
import os
import re
import urllib.parse
import urllib.request
import zipfile

from esteira import scene3d_assets as assets

SI_API = "https://api.si.edu/openaccess/api/v1.0/search"
SI_PREFIX = "si:"
SI_PAGE = 1000
SI_FOLDER = assets.FOLDER / "smithsonian"
SKETCHFAB_API = "https://api.sketchfab.com/v3"
SKETCHFAB_PREFIX = "sketchfab:"
SKETCHFAB_LICENSES = {"by": "CC BY 4.0", "cc0": "CC0"}
ICONIFY = "https://api.iconify.design"
ICONS = assets.FOLDER / "icons"
ICON_LICENSES = {"MIT", "Apache-2.0", "ISC", "CC0-1.0", "CC-BY-4.0", "CC-BY-3.0", "OFL-1.1",
                 "BSD-2-Clause", "BSD-3-Clause", "Unlicense"}
ICON_SETS = ("simple-icons", "cib", "devicon", "mdi", "carbon", "tabler", "material-symbols",
             "ph", "lucide", "fluent")  # brands first (mono paths: Blender's SVG import skips
# gradients, so colored "logos" come out grey; the brand color is applied instead), then symbols
SKY = assets.FOLDER / "sky"
SKY_WIDTH = 4096  # px: a backdrop seen behind full HD frames
NATURAL_EARTH = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
                 "ne_50m_admin_0_countries.geojson")
MAPS = assets.FOLDER / "maps"
SPACE_IMAGES = [  # (site, id, words for matching)
    ("hubble", "heic0506a", "whirlpool galaxy m51 spiral galaxy"),
    ("hubble", "heic1501a", "pillars of creation eagle nebula visible"),
    ("hubble", "heic0715a", "star cluster birth ngc 3603 nebula"),
    ("hubble", "heic0601a", "orion nebula star nursery"),
    ("hubble", "heic1509a", "westerlund 2 star cluster gas"),
    ("hubble", "heic0604a", "messier 82 starburst galaxy cigar"),
    ("hubble", "heic0910e", "carina nebula visible"),
    ("hubble", "heic1608a", "bubble nebula"),
    ("hubble", "heic0707a", "carina nebula star birth extreme panorama"),
    ("hubble", "heic1107a", "rose of galaxies interacting galaxies arp 273"),
    ("hubble", "heic0406a", "ultra deep field galaxies galore early universe"),
    ("hubble", "heic1323a", "variable star rs puppis light echo"),
    ("hubble", "heic0817a", "ngc 1275 perseus galaxy magnetic filaments"),
    ("hubble", "heic1118a", "s106 star-forming region bipolar nebula"),
    ("hubble", "heic2007a", "tapestry starbirth large magellanic cloud nebula"),
    ("webb", "weic2205a", "cosmic cliffs carina nebula infrared"),
    ("webb", "weic2216a", "pillars of creation infrared stars"),
    ("webb", "weic2207a", "southern ring nebula planetary nebula dying star"),
    ("webb", "weic2208a", "stephan's quintet galaxy group collision"),
    ("webb", "weic2209a", "first deep field galaxy cluster lensing"),
    ("webb", "weic2211a", "cartwheel galaxy ring collision"),
    ("webb", "weic2301a", "ngc 346 small magellanic cloud star cluster"),
    ("webb", "weic2305a", "pandora's cluster abell 2744 galaxies"),
    ("webb", "weic2327a", "macs0416 galaxy cluster hubble webb"),
    ("webb", "weic2219a", "protostar l1527 hourglass"),
    ("webb", "weic2316a", "rho ophiuchi cloud star formation"),
    ("webb", "weic2212a", "tarantula nebula 30 doradus"),
]
SPACE_SITES = {"hubble": ("https://esahubble.org/images/", "https://cdn.esahubble.org"),
               "webb": ("https://esawebb.org/images/", "https://cdn.esawebb.org")}


def fetch_text(url, headers=None):
    merged = dict(assets.AGENT)
    merged.update(headers or {})
    request = urllib.request.Request(url, headers=merged)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", "replace")


# ---------------------------------------------------------------- Smithsonian 3D (CC0)

def si_key():
    return os.environ.get("SI_API_KEY") or "DEMO_KEY"


def si_glb(row):
    """(glb url, text) of a CC0 Open Access row with a 3D package, or None."""
    content = row.get("content", {})
    described = content.get("descriptiveNonRepeating", {})
    if described.get("metadata_usage", {}).get("access") != "CC0":
        return None
    best = None
    for media in described.get("online_media", {}).get("media", []):
        if media.get("type") != "3d_voyager":
            continue
        for resource in media.get("resources", []):
            url = resource.get("url", "")
            if not url.endswith(".glb") or "draco" in url:
                continue
            if best is None or "Low Resolution" in resource.get("category", ""):
                best = url  # low resolution (~150K triangles) is plenty in a full HD frame
    if best is None:
        return None
    notes = content.get("freetext", {}).get("notes", [])
    note = notes[0].get("content", "")[:160] if notes else ""
    unit = described.get("data_source", "")
    return best, f"{row.get('title', '')}, {unit}, {note}".strip(", ")


def smithsonian_models():
    """Catalog items (slug `si:<glb url>`) of every CC0 Smithsonian 3D model."""
    items = []
    start = 0
    total = 1
    while start < total:
        query = urllib.parse.urlencode({"q": '"3d_package"', "rows": SI_PAGE, "start": start,
                                        "api_key": si_key()})
        response = json.loads(fetch_text(f"{SI_API}?{query}"))["response"]
        total = response.get("rowCount", 0)
        rows = response.get("rows", [])
        if not rows:
            break
        for row in rows:
            found = si_glb(row)
            if found:
                items.append({"slug": SI_PREFIX + found[0], "text": found[1]})
        start += SI_PAGE
    return items


def museum_catalog():
    """Smithsonian items of the model catalog; adds them to a catalog synced before them."""
    catalog = assets.load_catalog()
    found = []
    for item in catalog.get("model", []):
        if item["slug"].startswith(SI_PREFIX):
            found.append(item)
    if found:
        return found
    found = smithsonian_models()
    catalog.setdefault("model", []).extend(found)
    assets.CATALOG.write_text(json.dumps(catalog, ensure_ascii=False))
    return found


def fetch_smithsonian(slug):
    url = slug[len(SI_PREFIX):]
    package = re.search(r"3d_package:([0-9a-f-]+)", url)
    folder = SI_FOLDER / (package.group(1) if package else "misc")
    return str(assets.download(url, folder / url.rsplit("/", 1)[-1]))


# ---------------------------------------------------------------- Sketchfab (needs a token)

def sketchfab_token():
    return os.environ.get("SKETCHFAB_TOKEN", "")


def sketchfab_search(query, count=12):
    """[(uid, text, credit)] of downloadable CC BY / CC0 models."""
    found = []
    for license_slug, license_name in SKETCHFAB_LICENSES.items():
        params = urllib.parse.urlencode({"type": "models", "q": query, "downloadable": "true",
                                         "license": license_slug, "count": count})
        data = json.loads(fetch_text(f"{SKETCHFAB_API}/search?{params}"))
        for model in data.get("results", []):
            author = model.get("user", {}).get("displayName", "unknown")
            tags = []
            for tag in model.get("tags", []):
                tags.append(tag.get("name", ""))
            text = f"{model.get('name', '')}, {', '.join(tags)}"
            credit = f"\"{model.get('name', '')}\" by {author} ({license_name}), via Sketchfab"
            found.append((model["uid"], text, credit))
    return found


def sketchfab_resolve(query):
    """(slug, file) of the closest Sketchfab model, or (None, None) without a token or match."""
    if not sketchfab_token():
        return None, None
    candidates = sketchfab_search(query)
    if not candidates:
        return None, None
    best = candidates[0]
    best_score = -1.0
    for candidate in candidates:
        score = assets.lexical_score(query, candidate[1])
        if score > best_score:
            best, best_score = candidate, score
    if best_score <= 0:
        return None, None
    slug = SKETCHFAB_PREFIX + best[0]
    path = fetch_sketchfab(slug)
    from esteira import scene3d_packs
    scene3d_packs.add_credit(path, best[2])
    return slug, path


def fetch_sketchfab(slug):
    """The model's glTF (unzipped) through the download API; needs SKETCHFAB_TOKEN."""
    uid = slug[len(SKETCHFAB_PREFIX):]
    folder = assets.FOLDER / "sketchfab" / uid
    for existing in sorted(folder.glob("**/*.gltf")) + sorted(folder.glob("**/*.glb")):
        return str(existing)
    headers = {"Authorization": f"Token {sketchfab_token()}"}
    links = json.loads(fetch_text(f"{SKETCHFAB_API}/models/{uid}/download", headers))
    archive = assets.download(links["gltf"]["url"], folder / "model.zip")
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            if name.startswith("/") or ".." in name:
                raise OSError(f"unsafe path in Sketchfab archive: {name}")
        bundle.extractall(folder)
    archive.unlink()
    for found in sorted(folder.glob("**/*.gltf")) + sorted(folder.glob("**/*.glb")):
        return str(found)
    raise OSError(f"no glTF in the Sketchfab download of {uid}")


# ---------------------------------------------------------------- Iconify icons

def icon_collections():
    """{prefix: {"license": spdx, "name": ..., "author": ...}}, cached."""
    path = ICONS / "collections.json"
    if path.exists():
        return json.loads(path.read_text())
    data = json.loads(fetch_text(f"{ICONIFY}/collections"))
    collections = {}
    for prefix, info in data.items():
        collections[prefix] = {"license": info.get("license", {}).get("spdx", ""),
                               "name": info.get("name", prefix),
                               "author": info.get("author", {}).get("name", "")}
    ICONS.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(collections, ensure_ascii=False))
    return collections


def usable_icon(name, collections):
    prefix = name.split(":", 1)[0]
    return collections.get(prefix, {}).get("license") in ICON_LICENSES


def pick_icon(names, collections):
    """The best icon among search results: a usable license, preferred sets first."""
    usable = []
    for name in names:
        if usable_icon(name, collections):
            usable.append(name)
    for prefix in ICON_SETS:
        for name in usable:
            if name.startswith(prefix + ":"):
                return name
    return usable[0] if usable else None


def icon_name(text):
    """`prefix:name` for a description ("database", "python logo") or a given `prefix:name`."""
    wanted = text.strip().lower()
    collections = icon_collections()
    if re.fullmatch(r"[a-z0-9-]+:[a-z0-9-]+", wanted):
        return wanted if usable_icon(wanted, collections) else None
    query = urllib.parse.urlencode({"query": wanted.replace(" logo", ""), "limit": 64})
    names = json.loads(fetch_text(f"{ICONIFY}/search?{query}")).get("icons", [])
    return pick_icon(names, collections)


def srgb_to_linear(channel):
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def brand_color(name):
    """Official color (linear RGB, for Blender) of a Simple Icons brand, or None."""
    prefix, icon = name.split(":", 1)
    if prefix != "simple-icons":
        return None
    from esteira import hand_overlay
    code = hand_overlay.brand_colors().get(icon)
    if not code:
        return None
    color = []
    for start in (0, 2, 4):
        color.append(round(srgb_to_linear(int(code[start:start + 2], 16) / 255), 4))
    return color


def icon_svg(text):
    """(local SVG, brand color or None) of the icon for `text` (credited when the license asks),
    or (None, None)."""
    name = icon_name(text)
    if not name:
        return None, None
    prefix, icon = name.split(":", 1)
    target = ICONS / prefix / f"{icon}.svg"
    if not target.exists():
        svg = fetch_text(f"{ICONIFY}/{prefix}/{icon}.svg?color=%23ffffff")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(svg)
    info = icon_collections().get(prefix, {})
    if info.get("license", "").startswith("CC-BY"):
        from esteira import scene3d_packs
        scene3d_packs.add_credit(target, f"Icon \"{icon}\" from {info.get('name')} by "
                                         f"{info.get('author')} ({info['license']})")
    return str(target), brand_color(name)


# ---------------------------------------------------------------- ESA/Hubble and ESA/Webb sky

def space_match(text):
    """(site, id) of the space photo whose words best match `text`, or None."""
    words = set(re.findall(r"[a-z0-9']+", text.lower()))
    best = None
    best_score = 0
    for site, image, description in SPACE_IMAGES:
        score = len(words & set(description.split()))
        if score > best_score:
            best, best_score = (site, image), score
    return best


def credit_of(page):
    found = re.search(r'class="credit">(.*?)</div>', page, re.S)
    if not found:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", found.group(1))).strip()


def space_image(site, image):
    """Local JPEG (SKY_WIDTH wide) of an ESA photo; the full-size original is not kept."""
    target = SKY / f"{image}.jpg"
    if target.exists():
        return str(target)
    page_url, cdn = SPACE_SITES[site]
    page = fetch_text(f"{page_url}{image}/")
    title = re.search(r'og:title" content="([^"]*)', page)
    original = assets.download(f"{cdn}/archives/images/large/{image}.jpg",
                               SKY / f"{image}_large.jpg")
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None  # the originals are huge mosaics
    with Image.open(original) as photo:
        photo.thumbnail((SKY_WIDTH, SKY_WIDTH))
        photo.convert("RGB").save(target, quality=92)
    original.unlink()
    from esteira import scene3d_packs
    name = title.group(1) if title else image
    scene3d_packs.add_credit(target, f"{name}: {credit_of(page)} (CC BY 4.0)")
    return str(target)


def sky_for(text):
    found = space_match(text)
    if not found:
        return ""
    return space_image(*found)


# ---------------------------------------------------------------- Natural Earth countries

def countries_file():
    return str(assets.download(NATURAL_EARTH, MAPS / NATURAL_EARTH.rsplit("/", 1)[-1]))
