"""Explainer graphics in 3D (runs inside Blender): icons and maps, about 1 unit across ("scale"
sets the size).
- icon: an Iconify SVG (thing["icon_file"], resolved outside Blender) extruded into a solid
  badge standing upright and facing the camera (-y). Mono icons take the object's material;
  colored logos keep their own colors.
- map: Natural Earth countries (thing["map_file"]) lying flat, each a slab; the countries named
  in "text" ("Brasil, Argentina") rise and take the accent color, with their names floating
  above. With names the map is cut to the region around them; without, the whole world.
"""
import json
import math

import bmesh
import bpy
from mathutils import Vector
from scene3d_prefabs import empty, make_material  # Blender runs these as top-level modules

GRAPHICS = ("icon", "map")
ICON_DEPTH = 0.06  # extrusion, in the icon's 1-unit size
ICON_BEVEL = 0.004
WHITE = 0.9  # an imported fill this bright on every channel is the mono icon's placeholder
LAND = ([0.3, 0.31, 0.29], [0.36, 0.35, 0.32], [0.26, 0.27, 0.26])  # neighbors stay apart
ACCENT = [0.95, 0.32, 0.03]  # AgX lifts bright colors toward white: keep them saturated
OCEAN = [0.01, 0.03, 0.07]
SLAB = 0.006  # country thickness, in the map's 1-unit width
RISE = 0.035  # thickness of the named countries
MARGIN = 0.6  # share of the named region's size shown around it
MIN_SPAN = 25.0  # degrees: the smallest region shown
WORLD = (-180.0, -58.0, 180.0, 84.0)  # lon/lat box of the whole-world map (no Antarctica)
NAME_KEYS = ("NAME", "NAME_LONG", "ADMIN", "NAME_PT", "NAME_ES", "SOVEREIGNT")


# ---------------------------------------------------------------- icon

def imported_curves(before):
    found = []
    for obj in set(bpy.data.objects) - before:
        if obj.type == "CURVE":
            found.append(obj)
    return found


def curve_bounds(curves):
    low = Vector((1e9, 1e9, 1e9))
    high = Vector((-1e9, -1e9, -1e9))
    for obj in curves:
        for corner in obj.bound_box:
            point = obj.matrix_world @ Vector(corner)
            for axis in range(3):
                low[axis] = min(low[axis], point[axis])
                high[axis] = max(high[axis], point[axis])
    return low, high


def mono(curves):
    """Every imported fill is the white placeholder (single-color icon sets)."""
    for obj in curves:
        for material in obj.data.materials:
            if material is None:
                continue
            color = material.diffuse_color
            if min(color[0], color[1], color[2]) < WHITE:
                return False
    return True


def add_icon(thing):
    root = empty(thing["id"])
    path = thing.get("icon_file")
    if not path:
        return root
    before = set(bpy.data.objects)
    bpy.ops.import_curve.svg(filepath=path)
    curves = imported_curves(before)
    if not curves:
        return root
    bpy.context.view_layer.update()
    low, high = curve_bounds(curves)
    size = max(high.x - low.x, high.y - low.y) or 1.0
    center = (low + high) / 2
    holder = empty(thing["id"] + "_svg", root)
    holder.rotation_euler = (math.radians(90), 0, 0)  # SVG lies on XY: stand it up, face -y
    holder.scale = (1 / size, 1 / size, 1 / size)
    look = None
    if mono(curves):
        look = make_material(thing["id"] + "_icon", dict(thing["material"], maps={}, share=1.0))
    for obj in curves:
        obj.data.dimensions = "2D"
        obj.data.fill_mode = "BOTH"
        obj.data.extrude = ICON_DEPTH * size / 2
        obj.data.bevel_depth = ICON_BEVEL * size
        obj.data.bevel_resolution = 3
        obj.location -= center
        obj.parent = holder
        if look is not None:
            obj.data.materials.clear()
            obj.data.materials.append(look)
    return root


# ---------------------------------------------------------------- map

def ring_box(ring):
    low_x, low_y, high_x, high_y = 1e9, 1e9, -1e9, -1e9
    for x, y in ring:
        low_x, low_y = min(low_x, x), min(low_y, y)
        high_x, high_y = max(high_x, x), max(high_y, y)
    return low_x, low_y, high_x, high_y


def outer_rings(geometry):
    """Exterior rings ([(lon, lat)]) of a Polygon or MultiPolygon; holes are left out."""
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"][0]]
    rings = []
    for polygon in geometry["coordinates"]:
        rings.append(polygon[0])
    return rings


def names_of(feature):
    names = set()
    for key in NAME_KEYS:
        value = feature["properties"].get(key)
        if value:
            names.add(str(value).lower())
    return names


def wanted_names(text):
    names = []
    for name in (text or "").split(","):
        if name.strip():
            names.append(name.strip().lower())
    return names


def region(features, wanted):
    """lon/lat box shown: around the named countries (with MARGIN), or the whole world."""
    boxes = []
    for feature in features:
        if names_of(feature) & set(wanted):
            for ring in outer_rings(feature["geometry"]):
                boxes.append(ring_box(ring))
    if not boxes:
        return WORLD
    low_x, low_y, high_x, high_y = boxes[0]
    for box in boxes[1:]:
        low_x, low_y = min(low_x, box[0]), min(low_y, box[1])
        high_x, high_y = max(high_x, box[2]), max(high_y, box[3])
    pad_x = max((high_x - low_x) * MARGIN, (MIN_SPAN - (high_x - low_x)) / 2, 0)
    pad_y = max((high_y - low_y) * MARGIN, (MIN_SPAN - (high_y - low_y)) / 2, 0)
    return (max(-180, low_x - pad_x), max(-85, low_y - pad_y),
            min(180, high_x + pad_x), min(85, high_y + pad_y))


def inside(point, axis, limit, above):
    if above:
        return point[axis] >= limit
    return point[axis] <= limit


def crossing(a, b, axis, limit):
    share = (limit - a[axis]) / ((b[axis] - a[axis]) or 1e-9)
    point = [a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share]
    point[axis] = limit
    return tuple(point)


def clip_edge(points, axis, limit, above):
    """One Sutherland-Hodgman pass: keeps the part of a ring on the inner side of an edge."""
    kept = []
    for index, current in enumerate(points):
        previous = points[index - 1]
        if inside(current, axis, limit, above):
            if not inside(previous, axis, limit, above):
                kept.append(crossing(previous, current, axis, limit))
            kept.append(current)
        elif inside(previous, axis, limit, above):
            kept.append(crossing(previous, current, axis, limit))
    return kept


def clip_ring(ring, box):
    low_x, low_y, high_x, high_y = box
    points = list(ring)
    if points and points[0] == points[-1]:
        points = points[:-1]
    for axis, limit, above in ((0, low_x, True), (0, high_x, False), (1, low_y, True),
                               (1, high_y, False)):
        if points:
            points = clip_edge(points, axis, limit, above)
    return points


def project(box):
    """lon/lat → map units: equirectangular squeezed by cos(middle latitude), 1 unit wide."""
    low_x, low_y, high_x, high_y = box
    squeeze = math.cos(math.radians((low_y + high_y) / 2))
    width = (high_x - low_x) * squeeze or 1.0
    middle = ((low_x + high_x) / 2, (low_y + high_y) / 2)
    return middle, squeeze, width


def to_map(lon, lat, frame, z=0.0):
    middle, squeeze, width = frame
    return ((lon - middle[0]) * squeeze / width, (lat - middle[1]) / width, z)


def slab(name, root, rings, frame, height, material):
    """Flat polygons (already clipped, not closed) thickened upward by `height`."""
    points = []
    faces = []
    for ring in rings:
        face = []
        for lon, lat in ring:
            face.append(len(points))
            points.append(to_map(lon, lat, frame))
        if len(face) >= 3:
            faces.append(face)
    if not faces:
        return None
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    shape = bmesh.new()
    shape.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces[:])
    for face in shape.faces:
        if face.normal.z < 0:  # rings wound clockwise: every face points up before extruding
            face.normal_flip()
    grown = bmesh.ops.extrude_face_region(shape, geom=shape.faces[:])
    raised = []
    for element in grown["geom"]:
        if isinstance(element, bmesh.types.BMVert):
            raised.append(element)
    bmesh.ops.translate(shape, verts=raised, vec=(0, 0, height))
    # ear clipping: Blender's default fan over a concave coastline leaves sliver triangles
    bmesh.ops.triangulate(shape, faces=shape.faces[:], quad_method="BEAUTY",
                          ngon_method="EAR_CLIP")
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces[:])
    shape.to_mesh(mesh)
    shape.free()
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = root
    return obj


def label(name, root, text, location):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = text
    curve.align_x = "CENTER"
    curve.size = 0.035
    curve.extrude = 0.002
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.parent = root
    obj.location = location
    obj.rotation_euler = (math.radians(60), 0, 0)  # leans toward a camera in front, above
    return obj


def ring_center(rings):
    total = Vector((0, 0, 0))
    count = 0
    for ring in rings:
        for lon, lat in ring:
            total += Vector((lon, lat, 0))
            count += 1
    return total / max(1, count)


def add_map(thing):
    root = empty(thing["id"])
    path = thing.get("map_file")
    if not path:
        return root
    with open(path, encoding="utf-8") as handle:
        features = json.load(handle)["features"]
    wanted = wanted_names(thing.get("text"))
    box = region(features, wanted)
    frame = project(box)
    ocean = make_material(thing["id"] + "_ocean", {"color": OCEAN, "metallic": 0.0,
                                                   "roughness": 0.35, "emission": 0.0,
                                                   "alpha": 1.0})
    sea = slab(thing["id"] + "_sea", root, [[(box[0], box[1]), (box[2], box[1]),
                                             (box[2], box[3]), (box[0], box[3])]],
               frame, 0.004, ocean)
    sea.location.z = -0.004  # the sea sits just under the coast
    lands = []
    for index, color in enumerate(LAND):
        lands.append(make_material(f"{thing['id']}_land_{index}",
                                   {"color": color, "metallic": 0.0, "roughness": 0.8,
                                    "emission": 0.0, "alpha": 1.0}))
    accent_color = thing["material"]["color"]
    if accent_color == [0.8, 0.8, 0.8]:  # the default grey: use the map's accent
        accent_color = ACCENT
    accent = make_material(thing["id"] + "_accent", {"color": accent_color, "metallic": 0.1,
                                                     "roughness": 0.45, "emission": 0.0,
                                                     "alpha": 1.0})
    for index, feature in enumerate(features):
        rings = []
        for ring in outer_rings(feature["geometry"]):
            clipped = clip_ring(ring, box)
            if len(clipped) >= 3:
                rings.append(clipped)
        if not rings:
            continue
        named = bool(names_of(feature) & set(wanted))
        look = accent if named else lands[index % len(LAND)]
        lift = RISE if named else SLAB
        slab(f"{thing['id']}_country_{index}", root, rings, frame, lift, look)
        if named:
            center = ring_center(rings)
            title = feature["properties"].get("NAME_PT") or feature["properties"].get("NAME")
            label(f"{thing['id']}_name_{index}", root, str(title),
                  to_map(center.x, center.y, frame, RISE + 0.03))
    return root


BUILDERS = {"icon": add_icon, "map": add_map}


def add_graphic(thing):
    return BUILDERS[thing["kind"]](thing)
