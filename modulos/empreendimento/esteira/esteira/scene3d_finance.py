"""Finance scenery prefabs (runs inside Blender): a house to buy or sell and a trading screen.
Built from geometry with library PBR textures (Poly Haven CC0, resolved outside Blender into
thing["maps"]); about 1 unit across, the scene's "scale" sets the size.
- house: walls, gable roof, door, windows with glass, a chimney;
- stock_screen: monitor on a stand whose screen shows a candlestick chart (a seeded random walk,
  green up / red down) over a grid; `text` "up" or "down" sets the trend.
"""
import math
import random

import bpy
from scene3d_prefabs import empty, make_material, part  # Blender runs these as top-level modules

FINANCE = ("house", "stock_screen")
PLAIN = {"metallic": 0.0, "roughness": 0.6, "emission": 0.0, "alpha": 1.0}
COLORS = {"wall": [0.6, 0.3, 0.22], "roof": [0.35, 0.15, 0.1], "door": [0.35, 0.22, 0.12],
          "trim": [0.9, 0.9, 0.88]}
CANDLES = 24
GREEN = [0.0, 0.9, 0.3]
RED = [1.0, 0.1, 0.12]


def textured(owner, role, maps, tile):
    data = dict(PLAIN, color=COLORS[role], maps=maps.get(role) or {}, tile=tile, share=1.0)
    return make_material(f"{owner}_{role}", data)


def glass(owner):
    return make_material(owner + "_glass", {"color": [0.05, 0.08, 0.1], "metallic": 0.0,
                                            "roughness": 0.03, "emission": 0.0, "alpha": 1.0})


def gable(name, root, x, material):
    """Triangle wall between the top of the walls (z 0.36) and the ridge (35 degree slopes)."""
    ridge = 0.36 + 0.32 * math.tan(math.radians(35))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, -0.32, 0.36), (x, 0.32, 0.36), (x, 0.0, ridge)], [], [(0, 1, 2)])
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = root
    return obj


def add_house(thing):
    root = empty(thing["id"])
    owner = thing["id"]
    maps = thing.get("maps") or {}
    wall = textured(owner, "wall", maps, 4)
    part(owner + "_walls", "cube", root, (0, 0, 0.18), (0.5, 0.32, 0.18), wall)
    roof = textured(owner, "roof", maps, 3)
    for side in (-1, 1):  # two slopes of a gable roof, 35 degrees
        slope = part(f"{owner}_roof_{side}", "cube", root, (0, side * 0.17, 0.46),
                     (0.54, 0.2, 0.012), roof)
        slope.rotation_euler = (math.radians(-35 * side), 0, 0)
    trim = textured(owner, "trim", maps, 2)
    for side in (-1, 1):  # gable ends: triangles closing the roof
        gable(f"{owner}_gable_{side}", root, side * 0.5, wall)
    door = textured(owner, "door", maps, 1)
    part(owner + "_door", "cube", root, (0, -0.322, 0.11), (0.06, 0.005, 0.11), door)
    window = glass(owner)
    for x in (-0.3, 0.3):
        part(f"{owner}_window_{x}", "cube", root, (x, -0.322, 0.2), (0.08, 0.004, 0.06), window)
        part(f"{owner}_sill_{x}", "cube", root, (x, -0.33, 0.135), (0.095, 0.012, 0.008), trim)
    part(owner + "_chimney", "cube", root, (0.3, 0.12, 0.55), (0.04, 0.04, 0.1), wall)
    return root


def prices(trend, seed=11):
    """Seeded random walk of CANDLES (open, close, low, high), drifting up or down."""
    rng = random.Random(seed)
    drift = 0.02 if trend != "down" else -0.02
    level = 0.5
    candles = []
    for _ in range(CANDLES):
        opening = level
        level = min(0.95, max(0.05, level + drift + rng.uniform(-0.06, 0.06)))
        low = min(opening, level) - rng.uniform(0.0, 0.03)
        high = max(opening, level) + rng.uniform(0.0, 0.03)
        candles.append((opening, level, low, high))
    return candles


def glow(owner, name, color, strength):
    return make_material(f"{owner}_{name}", {"color": color, "metallic": 0.0, "roughness": 0.4,
                                              "emission": strength, "alpha": 1.0})


def add_stock_screen(thing):
    root = empty(thing["id"])
    owner = thing["id"]
    bezel = make_material(owner + "_bezel", {"color": [0.02, 0.02, 0.025], "metallic": 0.3,
                                             "roughness": 0.35, "emission": 0.0, "alpha": 1.0})
    part(owner + "_frame", "cube", root, (0, 0, 0.34), (0.5, 0.02, 0.29), bezel, True)
    part(owner + "_panel", "cube", root, (0, -0.021, 0.34), (0.48, 0.001, 0.27),
         glow(owner, "panel", [0.015, 0.02, 0.04], 0.25))
    part(owner + "_neck", "cube", root, (0, 0.03, 0.04), (0.03, 0.015, 0.06), bezel)
    part(owner + "_foot", "cube", root, (0, 0.0, -0.02), (0.16, 0.08, 0.008), bezel)
    grid = glow(owner, "grid", [0.2, 0.25, 0.35], 0.4)
    for row in range(5):
        z = 0.12 + row * 0.11
        part(f"{owner}_grid_{row}", "cube", root, (0, -0.023, z), (0.44, 0.0005, 0.0015), grid)
    up = glow(owner, "up", GREEN, 1.6)  # AgX desaturates bright emission: keep it moderate
    down = glow(owner, "down", RED, 1.6)
    trend = (thing.get("text") or "up").strip().lower()
    width = 0.84 / CANDLES
    for index, (opening, closing, low, high) in enumerate(prices(trend)):
        x = -0.42 + width * (index + 0.5)
        look = up if closing >= opening else down
        body_low, body_high = sorted((opening, closing))
        body = max(body_high - body_low, 0.008)
        z = 0.1 + 0.5 * (body_low + body / 2)
        part(f"{owner}_body_{index}", "cube", root, (x, -0.024, z),
             (width * 0.32, 0.001, 0.25 * body), look)
        part(f"{owner}_wick_{index}", "cube", root, (x, -0.0235, 0.1 + 0.5 * (low + high) / 2),
             (0.0015, 0.0005, 0.25 * (high - low)), look)
    return root


BUILDERS = {"house": add_house, "stock_screen": add_stock_screen}


def add_finance(thing):
    return BUILDERS[thing["kind"]](thing)
