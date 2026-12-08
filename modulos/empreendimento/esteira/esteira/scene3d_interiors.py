"""Interiors and hand props (runs inside Blender).

Rooms (plan from scene3d_rooms.py, in thing["room"]): floor, four walls and a ceiling whose
faces point inward with backface culling, so a camera outside sees through the near walls into
the set (how studio sets leave the camera side open); daylight windows on the back wall; ceiling
area lights; furniture imported and stood on the floor (or on the piece it sits on).

Hand props, real size in meters (scale [1, 1, 1]): phone, car_key, card, cash, document. A held
object is attached to the character's hand bone by the runner (`hold`).
"""
import math

import bpy
from mathutils import Vector
from scene3d_prefabs import empty, make_material, part  # Blender runs these as top-level modules

ROOM_KINDS = ("room",)
PROPS = ("phone", "car_key", "card", "cash", "document")
CEILING_LIGHT = 12.0  # watts per square meter of floor, spread over a grid of area lights
WINDOW_GLOW = 1.2
TILE = 0.5  # texture repeats per meter (Poly Haven materials span about 2 m)
PLAIN = {"metallic": 0.0, "roughness": 0.7, "emission": 0.0, "alpha": 1.0}


def surface(name, color, maps, tile, cull):
    data = dict(PLAIN, color=color, maps=maps or {}, tile=tile, share=1.0)
    material = make_material(name, data)
    material.use_backface_culling = cull
    if hasattr(material, "use_backface_culling_shadow"):
        material.use_backface_culling_shadow = False
    return material


def panel(name, root, corners, material):
    """Quad facing the side its corners wind counter-clockwise from (the inside of the room)."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(corners, [], [(0, 1, 2, 3)])
    mesh.uv_layers.new()
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = root
    obj.visible_shadow = not material.use_backface_culling  # set walls let the shot lights in
    return obj


def shell(owner, root, size, maps):
    width, depth, height = size
    x, y, z = width / 2, depth / 2, height
    floor = surface(owner + "_floor", [0.5, 0.4, 0.3], maps.get("floor"), TILE, False)
    wall = surface(owner + "_wall", [0.85, 0.84, 0.8], maps.get("wall"), TILE, True)
    ceiling = surface(owner + "_ceiling", [0.9, 0.9, 0.9], {}, 1, True)
    panel(owner + "_floor", root, [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], floor)
    panel(owner + "_ceiling", root, [(-x, -y, z), (-x, y, z), (x, y, z), (x, -y, z)], ceiling)
    panel(owner + "_back", root, [(-x, y, 0), (x, y, 0), (x, y, z), (-x, y, z)], wall)
    panel(owner + "_front", root, [(x, -y, 0), (-x, -y, 0), (-x, -y, z), (x, -y, z)], wall)
    panel(owner + "_left", root, [(-x, -y, 0), (-x, y, 0), (-x, y, z), (-x, -y, z)], wall)
    panel(owner + "_right", root, [(x, y, 0), (x, -y, 0), (x, -y, z), (x, y, z)], wall)


def windows(owner, root, size):
    """Daylight windows on the back wall: glowing panes in a dark frame."""
    width, depth, height = size
    sky = make_material(owner + "_daylight", {"color": [0.85, 0.92, 1.0], "metallic": 0.0,
                                              "roughness": 0.2, "emission": WINDOW_GLOW,
                                              "alpha": 1.0})
    frame = make_material(owner + "_window_frame", {"color": [0.08, 0.08, 0.09],
                                                    "metallic": 0.6, "roughness": 0.4,
                                                    "emission": 0.0, "alpha": 1.0})
    count = max(1, int(width / 3.5))
    pane = min(1.3, width / count * 0.32)
    for index in range(count):
        x = -width / 2 + width * (index + 0.5) / count
        location = (x, depth / 2 - 0.02, height * 0.55)
        part(f"{owner}_window_{index}", "cube", root, location,
             (pane, 0.01, height * 0.28), sky)
        part(f"{owner}_window_frame_{index}", "cube", root, (x, depth / 2 - 0.015, height * 0.55),
             (pane + 0.05, 0.008, height * 0.28 + 0.05), frame)


def ceiling_lights(owner, root, size):
    width, depth, height = size
    columns = max(1, round(width / 4))
    rows = max(1, round(depth / 4))
    energy = CEILING_LIGHT * width * depth / (columns * rows)
    for column in range(columns):
        for row in range(rows):
            light = bpy.data.lights.new(f"{owner}_ceiling_{column}_{row}", type="AREA")
            light.energy = energy
            light.size = 1.2
            light.use_shadow = False  # soft ambient; the shot lights cast the shadows
            obj = bpy.data.objects.new(light.name, light)
            bpy.context.collection.objects.link(obj)
            obj.parent = root
            obj.location = (-width / 2 + width * (column + 0.5) / columns,
                            -depth / 2 + depth * (row + 0.5) / rows, height - 0.05)


def import_piece(name, path, size):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    imported = set(bpy.data.objects) - before
    holder = empty(name)
    for obj in imported:
        if obj.parent is None:
            obj.parent = holder
    bpy.context.view_layer.update()
    low, high = corners(holder)
    largest = max(high - low) or 1.0
    factor = size / largest
    holder.scale = (factor, factor, factor)
    return holder


def corners(holder):
    low = Vector((1e9, 1e9, 1e9))
    high = Vector((-1e9, -1e9, -1e9))
    for obj in [holder, *holder.children_recursive]:
        if obj.type != "MESH":
            continue
        for corner in obj.bound_box:
            point = obj.matrix_world @ Vector(corner)
            for axis in range(3):
                low[axis] = min(low[axis], point[axis])
                high[axis] = max(high[axis], point[axis])
    return low, high


def furnish(owner, root, furniture):
    """Each piece stands on the floor, or on the top of the piece named in `on`."""
    placed = {}
    for index, piece in enumerate(furniture):
        holder = import_piece(f"{owner}_{piece['slug']}_{index}", piece["file"], piece["size"])
        holder.rotation_euler = (0, 0, math.radians(piece["turn"]))
        holder.location = (piece["at"][0], piece["at"][1], 0)
        bpy.context.view_layer.update()
        base = 0.0
        if piece["on"] in placed:
            base = corners(placed[piece["on"]])[1].z
        low, _ = corners(holder)
        holder.location.z += base - low.z
        holder.parent = root
        placed.setdefault(piece["slug"], holder)


def add_room(thing):
    root = empty(thing["id"])
    owner = thing["id"]
    room = thing.get("room") or {"size": [8, 6, 3], "maps": {}, "furniture": []}
    shell(owner, root, room["size"], room["maps"])
    windows(owner, root, room["size"])
    ceiling_lights(owner, root, room["size"])
    furnish(owner, root, room["furniture"])
    return root


# ---------------------------------------------------------------- hand props

def look(owner, name, color, metallic=0.0, roughness=0.4, emission=0.0):
    return make_material(f"{owner}_{name}", {"color": color, "metallic": metallic,
                                              "roughness": roughness, "emission": emission,
                                              "alpha": 1.0})


def add_phone(owner, root):
    """Smartphone 15 x 7.2 x 0.8 cm: black frame, lit screen facing -y."""
    part(owner + "_body", "cube", root, (0, 0, 0), (0.036, 0.004, 0.075),
         look(owner, "frame", [0.03, 0.03, 0.035], 0.8, 0.25), True)
    part(owner + "_screen", "cube", root, (0, -0.0041, 0.002), (0.033, 0.0002, 0.069),
         look(owner, "screen", [0.25, 0.5, 0.95], 0.0, 0.05, 1.2))


def add_car_key(owner, root):
    """Key fob 6 x 3 x 1.4 cm with a metal ring."""
    part(owner + "_fob", "cube", root, (0, 0, 0), (0.015, 0.007, 0.03),
         look(owner, "fob", [0.02, 0.02, 0.025], 0.1, 0.3), True)
    part(owner + "_button", "cylinder", root, (0, -0.0072, 0.008), (0.006, 0.006, 0.0008),
         look(owner, "button", [0.6, 0.6, 0.62], 0.8, 0.3))
    ring = part(owner + "_ring", "torus", root, (0, 0, 0.042), (0.012, 0.012, 0.012),
                look(owner, "ring", [0.8, 0.8, 0.8], 1.0, 0.2))
    ring.rotation_euler = (math.radians(90), 0, 0)


def add_card(owner, root):
    """Bank card 8.56 x 5.4 cm (ISO/IEC 7810 ID-1) with a gold chip."""
    part(owner + "_card", "cube", root, (0, 0, 0), (0.0428, 0.0004, 0.027),
         look(owner, "plastic", [0.05, 0.15, 0.45], 0.4, 0.25), True)
    part(owner + "_chip", "cube", root, (-0.022, -0.0005, 0.004), (0.005, 0.0002, 0.004),
         look(owner, "chip", [1.0, 0.76, 0.33], 1.0, 0.2))


def add_cash(owner, root):
    """A fan of banknotes 15.6 x 6.5 cm (Real notes are 14.2 to 15.6 cm long)."""
    note = look(owner, "note", [0.35, 0.55, 0.45], 0.0, 0.6)
    for index in range(5):
        sheet = part(f"{owner}_note_{index}", "cube", root, (0, -0.0004 * index, 0),
                     (0.078, 0.0002, 0.0325), note)
        sheet.rotation_euler = (0, math.radians(-12 + 6 * index), 0)


def add_document(owner, root):
    """A4 contract 21 x 29.7 cm: white sheet with grey text lines."""
    part(owner + "_sheet", "cube", root, (0, 0, 0), (0.105, 0.0004, 0.1485),
         look(owner, "paper", [0.95, 0.95, 0.93], 0.0, 0.8), False)
    ink = look(owner, "ink", [0.2, 0.2, 0.22], 0.0, 0.8)
    for row in range(14):
        width = 0.08 if row % 5 else 0.05
        part(f"{owner}_line_{row}", "cube", root, (-0.085 + width, -0.0006, 0.12 - row * 0.018),
             (width, 0.0001, 0.002), ink)


PROP_BUILDERS = {"phone": add_phone, "car_key": add_car_key, "card": add_card, "cash": add_cash,
                 "document": add_document}


def add_interior(thing):
    if thing["kind"] == "room":
        return add_room(thing)
    root = empty(thing["id"])
    PROP_BUILDERS[thing["kind"]](thing["id"], root)
    return root
