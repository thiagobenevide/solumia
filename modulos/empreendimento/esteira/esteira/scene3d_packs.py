"""Asset packs for realistic 3D scenes, installed on demand (when a scene needs them) or ahead of
time (`./dark scene3d-assets packs install <name>`).

Sources (open licenses only; the credits of what a video used go to `credits.txt` next to it):
- solar_system: planet maps by Solar System Scope (CC BY 4.0), hosted on Wikimedia Commons;
- moon: NASA CGI Moon Kit (public domain), Poly Haven regolith and rocks (CC0), rigged NASA EMU;
- earth_nature: Poly Haven grass/soil textures, trees and plants, daylight skies (CC0);
- spacecraft: NASA 3D Resources (256 satellites, probes, rockets; public domain), indexed into the
  model catalog and downloaded when a scene asks for one;
- deep_space: ESA/Hubble and ESA/Webb photos (CC BY 4.0) for the sky of space scenes;
- museum: Smithsonian Open Access 3D (CC0), ~1,400 artifacts, fossils and spacecraft in the catalog;
- world_map: Natural Earth countries (public domain) for map scenes;
- tech_icons / finance_icons: Iconify icons (open licenses) for explainer graphics.
NICHES groups packs by channel subject: `packs install <niche>` installs the group.
"""
import json
import time
import urllib.error
import urllib.parse

from esteira import scene3d_assets as assets

PLANETS = assets.FOLDER / "planets"
CREDITS = assets.FOLDER / "credits.json"
COMMONS = "https://commons.wikimedia.org/w/api.php"
SIZES = ("8k", "4k", "2k")
PAUSE = 1.5  # seconds between Commons API calls (they rate-limit bursts)
THUMB = 3840  # px: a standard Wikimedia thumbnail width, more than full HD needs
RETRIES = 5  # a 429 waits PAUSE * 2^n * 10 seconds before trying again
SSC = "Solar System Scope (CC BY 4.0), via Wikimedia Commons"
BODIES = {  # body → {role: Solar System Scope texture name}
    "sun": {"color": "sun"}, "mercury": {"color": "mercury"},
    "venus": {"color": "venus_atmosphere"}, "mars": {"color": "mars"},
    "earth": {"color": "earth_daymap", "clouds": "earth_clouds", "night": "earth_nightmap"},
    "moon": {"color": "moon"}, "jupiter": {"color": "jupiter"}, "saturn": {"color": "saturn"},
    "uranus": {"color": "uranus"}, "neptune": {"color": "neptune"},
}
RING = "saturn_ring_alpha"
NATURE = {"texture": ("grass ground meadow", "forest floor soil leaves", "dirt path"),
          "model": ("tree", "shrub bush", "grass clump", "fern plant", "flowers", "rock boulder"),
          "hdri": ("sunny meadow blue sky", "overcast forest")}
MOON = {"texture": ("moon surface regolith grey dust",), "model": ("rock_07", "rock_09",
                                                                    "boulder_01")}
PACKS = ("solar_system", "moon", "earth_nature", "spacecraft", "deep_space", "museum",
         "world_map", "tech_icons", "finance_icons")
TECH_ICONS = ("database", "server", "cloud", "api", "cpu", "code", "terminal", "network", "lock",
              "shield", "python", "javascript", "typescript", "java", "rust", "go", "docker",
              "kubernetes", "git", "github", "linux", "postgresql", "mysql", "mongodb", "redis",
              "apache kafka", "apache spark", "apache airflow", "amazon aws", "google cloud",
              "microsoft azure", "react", "nodejs", "fastapi", "flutter", "tensorflow", "pytorch")
FINANCE_ICONS = ("bank", "wallet", "credit card", "coin", "cash", "bitcoin", "ethereum",
                 "piggy bank", "chart line", "chart bar", "trending up", "trending down", "house",
                 "car", "briefcase", "percent", "calculator", "receipt", "safe", "handshake")
NICHES = {"technology": ("tech_icons", "museum"),
          "finance": ("finance_icons", "earth_nature"),
          "astronomy": ("solar_system", "moon", "spacecraft", "deep_space"),
          "history": ("world_map", "museum"),
          "all": PACKS}


# ---------------------------------------------------------------- credits

def credits():
    if not CREDITS.exists():
        return {}
    return json.loads(CREDITS.read_text())


def add_credit(path, text):
    known = credits()
    known[str(path)] = text
    CREDITS.parent.mkdir(parents=True, exist_ok=True)
    CREDITS.write_text(json.dumps(known, ensure_ascii=False, indent=1))


def credits_for(paths):
    """Credit lines (attribution licenses) of the files a scene used, without repeats."""
    known = credits()
    lines = []
    for path in paths:
        text = known.get(str(path))
        if text and text not in lines:
            lines.append(text)
    return lines


# ---------------------------------------------------------------- Wikimedia Commons

def commons_url(title):
    """(url, width) of a Commons file, or (None, 0)."""
    query = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "imageinfo",
                                    "iiprop": "url|size", "iiurlwidth": THUMB, "format": "json"})
    time.sleep(PAUSE)
    try:
        pages = assets.get_json(f"{COMMONS}?{query}")["query"]["pages"]
    except (OSError, ValueError, KeyError):
        return None, 0
    for page in pages.values():
        info = page.get("imageinfo")
        if info:
            # Wikimedia asks bots for standard thumbnail sizes, not the originals
            return info[0].get("thumburl") or info[0]["url"], info[0]["width"]
    return None, 0


def patient_download(url, target):
    """Download that waits out rate limits (HTTP 429) instead of failing the pack."""
    for attempt in range(RETRIES):
        try:
            return assets.download(url, target)
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == RETRIES - 1:
                raise
            wait = PAUSE * 10 * 2 ** attempt
            print(f"  rate limited, waiting {wait:.0f}s")
            time.sleep(wait)
    return None


def ssc_texture(name, extension="jpg"):
    """Largest Solar System Scope texture on Commons (8k → 4k → 2k): local path or None."""
    for size in SIZES:
        target = PLANETS / f"{name}_{size}.{extension}"
        if target.exists():
            return target
    for size in SIZES:
        url, _ = commons_url(f"File:Solarsystemscope_texture_{size}_{name}.{extension}")
        if url:
            target = PLANETS / f"{name}_{size}.{extension}"
            patient_download(url, target)
            add_credit(target, SSC)
            return target
    return None


# ---------------------------------------------------------------- packs

def install_solar_system():
    done = 0
    for roles in BODIES.values():
        for name in roles.values():
            done += 1 if ssc_texture(name) else 0
    done += 1 if ssc_texture(RING, "png") else 0
    return done


def install_library(wanted):
    done = 0
    for kind, queries in wanted.items():
        for query in queries:
            slug = query if "_" in query else None
            try:
                if slug:
                    assets.FETCH[kind](slug)
                    done += 1
                elif assets.resolve(query, kind)[0]:
                    done += 1
            except OSError as error:
                print(f"  ! {kind} '{query}': {error}")
    return done


def install_moon():
    done = install_library(MOON)
    done += 1 if ssc_texture("moon") else 0
    rig = assets.FOLDER / "nasa" / "astronaut_rig.blend"
    if not rig.exists():
        assets.build_rig()
    return done + 1


def install(name):
    """Downloads what a pack needs (only what is missing); returns how many items it has."""
    if name == "solar_system":
        return install_solar_system()
    if name == "moon":
        return install_moon()
    if name == "earth_nature":
        return install_library(NATURE)
    if name == "spacecraft":
        return len(assets.nasa_catalog())
    from esteira import scene3d_sources as sources
    if name == "deep_space":
        done = 0
        for site, image, _words in sources.SPACE_IMAGES:
            done += 1 if install_one(sources.space_image, site, image) else 0
        return done
    if name == "museum":
        return len(sources.museum_catalog())
    if name == "world_map":
        return 1 if sources.countries_file() else 0
    if name in ("tech_icons", "finance_icons"):
        done = 0
        for text in TECH_ICONS if name == "tech_icons" else FINANCE_ICONS:
            found = install_one(sources.icon_svg, text)
            done += 1 if found and found[0] else 0
        return done
    raise SystemExit(f"unknown pack {name}; packs: {', '.join(PACKS)}")


def install_one(fetch, *args):
    """One item of a pack; a failure is reported and the pack goes on."""
    try:
        return fetch(*args)
    except (OSError, ValueError) as error:
        print(f"  ! {' '.join(args)}: {error}")
        return None


def needed(data):
    """Packs a scene needs, from its ground and cast."""
    found = []
    ground = data.get("ground", "none")
    if ground == "moon":
        found.append("moon")
    if ground == "earth":
        found.append("earth_nature")
    for thing in data["objects"]:
        if thing["kind"] in BODIES and "solar_system" not in found:
            found.append("solar_system")
        if thing["kind"] == "model" and "spacecraft" not in found:
            found.append("spacecraft")
    return found


def ensure_for(data):
    """On-demand install: the scene asked for the Moon, a planet or a model → its pack."""
    for name in needed(data):
        try:
            install(name)
        except (OSError, SystemExit) as error:
            print(f"  ! pack {name} not installed: {error}")


# ---------------------------------------------------------------- planet maps for the runner

def body_photo(kind):
    """{color, clouds, ring}: local maps of a body (Solar System Scope; NASA maps as fallback)."""
    photo = {}
    for role, name in BODIES.get(kind, {}).items():
        found = ssc_texture_local(name)
        if found:
            photo[role] = str(found)
    if kind == "saturn":
        ring = ssc_texture_local(RING, "png")
        if ring:
            photo["ring"] = str(ring)
    if kind == "moon" and (PLANETS / "moon_height.tif").exists():
        photo["height"] = str(PLANETS / "moon_height.tif")
    if not photo.get("color"):
        legacy = {"earth": "earth_day.jpg", "moon": "moon_color.tif"}.get(kind)
        if legacy and (PLANETS / legacy).exists():
            photo["color"] = str(PLANETS / legacy)
    return photo


def ssc_texture_local(name, extension="jpg"):
    for size in SIZES:
        target = PLANETS / f"{name}_{size}.{extension}"
        if target.exists():
            return target
    return None
