"""Runs inside Blender: `blender -b --factory-startup -P scene3d_runner.py -- scene.json MODE OUT`.

MODE "stills" renders one still per shot (OUT/check_NN.png; without shots, start/middle/end);
MODE "video" renders OUT (an .mp4). The JSON was validated by `esteira.scene3d.Scene` and its
library files resolved by `scene3d.resolve_assets`; this file only translates it to bpy calls.

Shot language (Cutscene Agent): each shot gets its own camera computed from the subject's size
(framing), side (angle) and move; cameras switch with timeline markers. Captions are parented to
the camera of their shot, so they stay on screen, in front of everything, while the camera moves.
"""
import contextlib
import json
import math
import os
import random
import sys

import bpy  # only available inside Blender
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import scene3d_actions as actions  # noqa: E402
import scene3d_hands as hands  # noqa: E402
from scene3d_prefabs import PRIMITIVES, RIGS, SMOOTH, add_prefab, empty, make_material  # noqa: E402

FPS = 30
RESOLUTION = (1920, 1080)
LENS = 35
FILL_SHARE = 0.25
MIN_RADIUS = 0.03  # meters: small products (a chip, a wafer) still fill the frame
TEXT_LABEL = [1.0, 0.72, 0.2]  # amber, when the caption kept the default material color
TEXT_KEYS = ("visible", "color", "emission")  # captions do not move: they only appear and change
CAPTION_DEPTH = 0.3  # meters in front of the camera at least (closer than any subject)
CAPTION_FOCUS_SHARE = 0.9  # captions sit at this share of the focus distance: sharp under DOF
CAPTION_TOP = 0.84  # screen height (0 bottom, 1 top) of the first caption
CAPTION_STEP = 0.1
CAPTION_HEIGHT = 0.06  # a caption line is at most 6% of the frame height
CAPTION_WIDTH = 0.8
CAPTION_ROOM = 0.12  # with captions, the subject is framed this share of the frame lower
MAX_TILT = 20  # legacy single camera: degrees it may look down or up at its target
# Shot templates: how many subject radii fill half of the frame height, and where the camera sits.
FRAMING = {"wide": 1.6, "medium": 1.7, "close": 1.7, "detail": 1.0}
ANGLES = {"front": (0, 8), "three_quarter": (35, 10), "side": (80, 5), "high": (20, 35),
          "low": (15, -15)}
SIDES = {"center": (0, 0, 0), "front": (0, -1, 0), "behind": (0, 1, 0), "left": (-1, 0, 0),
         "right": (1, 0, 0), "above": (0, 0, 1), "below": (0, 0, -1)}
SCENERY_REACH = 20.0  # a wide shot also frames cast objects this close to its subject (no planets)
PLANETS = ("sun", "mercury", "venus", "earth", "moon", "mars", "jupiter", "saturn", "uranus",
           "neptune")
GROUND = {"moon": [0.42, 0.41, 0.39], "earth": [0.36, 0.32, 0.26]}  # base colors under the texture
GROUND_SIZE = 1500.0  # half width in meters (horizon far enough to look curved-free)
SKY_RADII = 22.0  # a planet in the sky is this many of its radii from the camera
SKY_RISE = 0.3  # its center at this share of the half frame height above the view line
SKY_ASIDE = 0.72  # and this share of the half frame width to the right (clear of subject, captions)
SKY_SPAN = 0.3  # deep-space photo: 1/0.3 tangent units wide around the view (~118 degrees)
GROUND_TILE = 2.0  # meters per texture repeat
PATCH_SIZE = 70.0  # half width of the detailed ground around the cast
PATCH_CUTS = 560  # grid subdivisions of the patch (~25 cm per quad; the normal map does finer)
RELIEF = 0.06  # meters of the texture's own height map
HILLS = 0.35  # meters of soft undulation
HILL_SCALE = 6.0  # meters between hill tops
FAR_CUTS = 300  # grid subdivisions of the far ground (~10 m quads)
FAR_HILLS = 6.0  # meters the far ground dips in broad swells (shading all the way to the horizon)
FAR_HILL_SCALE = 180.0  # meters between swells
PLANET_RADIUS_M = {"moon": 1_737_400.0, "earth": 6_371_000.0}  # the far ground follows the curve
SEAM_DROP = 0.2  # the flat far plane sits this much lower, under the patch edge
ROCKS = 60
ROCK_REACH = 35.0  # meters around the cast where rocks are scattered
CORRIDOR = 2.5  # meters each side of the walking line kept free of rocks
# Ground shapes the local LLM picks by name ("terrain"): hill height and spacing (m), craters and
# rocks on the detailed patch. Craters (Pike 1977): depth 0.2 D, rim 0.04 D, ejecta falling as
# (R/r)^3 (McGetchin 1973); sizes from the cumulative law N(>D) ~ D^-2; rocks N(>d) ~ d^-2.5.
TERRAIN = {
    "flat": {"hills": 0.08, "hill_scale": 6.0, "craters": 0, "rocks": 15},
    "rolling": {"hills": 1.2, "hill_scale": 22.0, "craters": 0, "rocks": 40},
    "cratered": {"hills": 0.35, "hill_scale": 6.0, "craters": 45, "rocks": 90},
    "rocky": {"hills": 0.5, "hill_scale": 8.0, "craters": 6, "rocks": 180},
}
CRATER_DIAMETER = (1.5, 30.0)  # meters, smallest and largest on the patch
ROCK_SIZE = (0.15, 2.5)  # meters
CLEAR_RAMP = 4.0  # meters over which the terrain rises from the clear walking path
SUN_ELEVATION = 14  # degrees above the horizon: long Apollo-photo shadows
HARD_SUN = {"key": 7.0, "rim": 0.8, "fill": 0.15}  # Moon: one hard sun, black sky, no air
SHOT_LIGHT = {"key": 4.0, "rim": 3.0, "fill": 1.2}  # sun strengths (W/m2 on the subject)
WHITE = (1.0, 1.0, 1.0)
# Light rigs the local LLM picks by name ("lighting"): strengths (W/m2 on the subject) and colors
# of key, rim and fill, the sun's elevation and softness (angle, degrees) on a surface, and area
# lights or suns per shot in the open. Colors follow color temperature (warm low sun ~3000 K,
# cool sky fill ~9000 K), as in cinematography's motivated lighting.
LIGHTING = {
    "studio_soft": {"key": 3.5, "rim": 2.0, "fill": 1.6, "key_color": (1.0, 0.97, 0.92),
                    "rim_color": (0.92, 0.96, 1.0), "fill_color": WHITE, "elevation": 35,
                    "spread": 8, "area": True},
    "golden_hour": {"key": 4.5, "rim": 3.5, "fill": 0.8, "key_color": (1.0, 0.70, 0.42),
                    "rim_color": (1.0, 0.58, 0.32), "fill_color": (0.55, 0.66, 1.0),
                    "elevation": 7, "spread": 2, "area": False},
    "midday": {"key": 6.0, "rim": 1.5, "fill": 1.5, "key_color": (1.0, 0.98, 0.95),
               "rim_color": WHITE, "fill_color": (0.70, 0.80, 1.0), "elevation": 62,
               "spread": 0.6, "area": False},
    "overcast": {"key": 1.6, "rim": 0.8, "fill": 2.4, "key_color": (0.94, 0.96, 1.0),
                 "rim_color": WHITE, "fill_color": (0.90, 0.94, 1.0), "elevation": 50,
                 "spread": 30, "area": True},
    "night": {"key": 1.2, "rim": 2.5, "fill": 0.2, "key_color": (0.55, 0.66, 1.0),
              "rim_color": (0.42, 0.55, 1.0), "fill_color": (0.30, 0.35, 0.60),
              "elevation": 30, "spread": 1, "area": False},
    "blue_hour": {"key": 1.0, "rim": 2.2, "fill": 0.6, "key_color": (0.60, 0.70, 1.0),
                  "rim_color": (1.0, 0.68, 0.45), "fill_color": (0.50, 0.60, 1.0),
                  "elevation": 3, "spread": 3, "area": False},
    "dramatic_rim": {"key": 1.4, "rim": 6.0, "fill": 0.12, "key_color": (1.0, 0.85, 0.70),
                     "rim_color": (0.70, 0.82, 1.0), "fill_color": WHITE, "elevation": 20,
                     "spread": 2, "area": True},
    "moon_sun": {**HARD_SUN, "key_color": WHITE, "rim_color": WHITE, "fill_color": WHITE,
                 "elevation": SUN_ELEVATION, "spread": 0.5, "area": False},
    "classic": {**SHOT_LIGHT, "key_color": WHITE, "rim_color": WHITE, "fill_color": WHITE,
                "elevation": SUN_ELEVATION, "spread": 3, "area": True},
}


def lighting_of(data):
    """The named rig of a scene; "auto" keeps the setting's own light (the Moon's hard sun,
    suns in space, soft area lights elsewhere)."""
    name = data.get("lighting", "auto")
    if name in LIGHTING:
        return LIGHTING[name]
    if data.get("ground") == "moon":
        return LIGHTING["moon_sun"]
    rig = dict(LIGHTING["classic"])
    rig["area"] = not data.get("stars")
    return rig
# Depth of field (blend_study: 91% of the reference cameras use it): f-number per framing, wide
# shots keep the whole place sharp, close-ups separate the subject from the background.
F_STOP = {"wide": 11.0, "medium": 5.6, "close": 2.8, "detail": 4.0}
PRODUCT_F_STOP = 8.0  # product shots: the whole object stays readable
AREA_SHARE = 0.35  # area light size as a share of its distance (reference median ~1 m at ~3 m)
HEAVY_MESH = 1_000_000
MIRRORED = {"y": False}  # legacy: camera moved to the character's front, lights follow


def arguments():
    args = sys.argv[sys.argv.index("--") + 1:]
    with open(args[0]) as handle:
        return json.load(handle), args[1], args[2]


def frame(time):
    return 1 + round(time * FPS)


def reset_scene(data):
    LOOK.clear()
    LOOK.update(data.get("reference") or {})
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x, scene.render.resolution_y = RESOLUTION
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = max(2, int(data["duration"] * FPS))
    film_look(scene)
    scene.render.resolution_percentage = 100  # always full HD (user rule)
    return scene


LOOK = {}  # technical look copied from a reference construction (scene3d.reference_look)


def film_look(scene):
    """AgX tone mapping (no clipped whites on the suit), ray-traced light and motion blur; a
    reference construction's tone mapping and exposure replace the defaults."""
    scene.view_settings.view_transform = "AgX"
    with contextlib.suppress(TypeError):
        scene.view_settings.look = "AgX - Medium High Contrast"
    with contextlib.suppress(TypeError):
        if LOOK.get("view_transform"):
            scene.view_settings.view_transform = LOOK["view_transform"]
            scene.view_settings.look = LOOK.get("look") or "None"
    if LOOK.get("exposure") is not None:
        scene.view_settings.exposure = LOOK["exposure"]
    eevee = scene.eevee
    for name, value in (("taa_render_samples", 64), ("use_raytracing", True),
                        ("use_shadow_jitter_viewport", True), ("use_gtao", True)):
        if hasattr(eevee, name):
            setattr(eevee, name, value)
    scene.render.use_motion_blur = True


def setup_world(scene, data):
    world = bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    background = nodes["Background"]
    background.inputs["Color"].default_value = (*data["background"], 1)
    if LOOK.get("world_strength") is not None and data.get("environment_file"):
        background.inputs["Strength"].default_value = LOOK["world_strength"]
    if data.get("stars"):
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 800
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.72
        ramp.color_ramp.elements[1].position = 0.74
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], background.inputs["Color"])
        on_surface = data.get("ground", "none") in GROUND
        if on_surface:  # exposed for a sunlit ground, only the brightest stars show, faintly
            ramp.color_ramp.elements[1].color = (0.3, 0.3, 0.3, 1)
        if data.get("sky_image") and not on_surface:  # deep fields: open space only
            space_photo(nodes, links, ramp, background, data["sky_image"])
    elif data.get("environment_file"):
        sky = nodes.new("ShaderNodeTexEnvironment")
        sky.image = bpy.data.images.load(data["environment_file"], check_existing=True)
        links.new(sky.outputs["Color"], background.inputs["Color"])
        if data.get("backdrop"):
            product_backdrop(nodes, links, background, data["backdrop"])


def space_photo(nodes, links, stars, background, path):
    """A deep-space photo (ESA/Hubble or Webb) on the sky in front of the first camera: gnomonic
    projection of the view direction (rotated by the "sky_turn" mapping so the camera looks at
    +y), clipped to the photo; the procedural stars stay everywhere else."""
    image = bpy.data.images.load(path, check_existing=True)
    width, height = image.size
    coordinates = nodes.new("ShaderNodeTexCoord")
    turn = nodes.new("ShaderNodeMapping")
    turn.name = "sky_turn"
    links.new(coordinates.outputs["Generated"], turn.inputs["Vector"])
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(turn.outputs["Vector"], split.inputs["Vector"])
    combine = nodes.new("ShaderNodeCombineXYZ")
    for axis, scale in (("X", SKY_SPAN), ("Z", SKY_SPAN * width / max(1, height))):
        ratio = nodes.new("ShaderNodeMath")
        ratio.operation = "DIVIDE"
        links.new(split.outputs[axis], ratio.inputs[0])
        links.new(split.outputs["Y"], ratio.inputs[1])
        place = nodes.new("ShaderNodeMath")
        place.operation = "MULTIPLY_ADD"
        links.new(ratio.outputs[0], place.inputs[0])
        place.inputs[1].default_value = scale
        place.inputs[2].default_value = 0.5
        links.new(place.outputs[0], combine.inputs["X" if axis == "X" else "Y"])
    photo = nodes.new("ShaderNodeTexImage")
    photo.image = image
    photo.extension = "CLIP"
    links.new(combine.outputs["Vector"], photo.inputs["Vector"])
    ahead = nodes.new("ShaderNodeMath")
    ahead.operation = "GREATER_THAN"
    links.new(split.outputs["Y"], ahead.inputs[0])
    ahead.inputs[1].default_value = 0.0
    seen = nodes.new("ShaderNodeMath")
    seen.operation = "MULTIPLY"
    links.new(photo.outputs["Alpha"], seen.inputs[0])
    links.new(ahead.outputs[0], seen.inputs[1])
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(seen.outputs[0], mix.inputs["Factor"])
    links.new(stars.outputs["Color"], mix.inputs["A"])
    links.new(photo.outputs["Color"], mix.inputs["B"])
    links.new(mix.outputs["Result"], background.inputs["Color"])


def aim_sky(scene, cameras):
    """Turns the sky photo to face the first shot's camera ((start, camera, target) tuples)."""
    turn = scene.world.node_tree.nodes.get("sky_turn") if scene.world else None
    if turn is None or not cameras:
        return
    forward = cameras[0][1].matrix_world.to_3x3() @ Vector((0, 0, -1))
    turn.inputs["Rotation"].default_value[2] = math.pi / 2 - math.atan2(forward.y, forward.x)


def product_backdrop(nodes, links, lighting, color):
    """Product photography: the studio lights the object and shows in its reflections, the
    camera sees a plain dark backdrop."""
    seen = nodes.new("ShaderNodeBackground")
    seen.inputs["Color"].default_value = (*color, 1)
    path = nodes.new("ShaderNodeLightPath")
    mix = nodes.new("ShaderNodeMixShader")
    links.new(path.outputs["Is Camera Ray"], mix.inputs["Fac"])
    links.new(lighting.outputs["Background"], mix.inputs[1])
    links.new(seen.outputs["Background"], mix.inputs[2])
    links.new(mix.outputs["Shader"], nodes["World Output"].inputs["Surface"])


def label_material(data):
    """Captions glow in their own color, so they read on white suits and black space alike."""
    label = dict(data)
    if min(label["color"]) > 0.7:
        label["color"] = TEXT_LABEL
    label["emission"] = max(label["emission"], 0.8)
    return label


def import_model(thing):
    """Library model (glTF) scaled so its largest side measures `scale[0]` meters."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=thing["asset_file"])
    imported = set(bpy.data.objects) - before
    root = empty(thing["id"])
    for obj in imported:
        if obj.parent is None:
            obj.parent = root
    bpy.context.view_layer.update()
    size = max(extent(root)) or 1.0
    factor = thing["scale"][0] / size
    root.scale = (factor, factor, factor)
    return root


def stand_in():
    """Plain cube when a library model was asked for but nothing matched."""
    PRIMITIVES["cube"]()
    return bpy.context.object


def add_object(thing):
    obj = add_prefab(thing)
    kind = thing["kind"]
    if obj is not None:
        pass
    elif kind == "model":
        obj = import_model(thing) if thing.get("asset_file") else stand_in()
    elif kind == "asset":
        bpy.ops.import_scene.gltf(filepath=os.path.expanduser(thing["asset"]))
        obj = bpy.context.selected_objects[0]
    elif kind == "text":
        bpy.ops.object.text_add()
        obj = bpy.context.object
        obj.data.body = thing["text"]
        obj.data.align_x = "CENTER"
    else:
        PRIMITIVES[kind]()
        obj = bpy.context.object
        if kind in SMOOTH:
            bpy.ops.object.shade_smooth()
    obj.name = thing["id"]
    obj.location = thing["location"]
    obj.rotation_euler = to_radians(thing["rotation"])
    if kind != "model":
        obj.scale = thing["scale"]
    if kind == "text":
        obj.data.materials.append(make_material(thing["id"], label_material(thing["material"])))
        obj.visible_shadow = False
    elif obj.type == "MESH" and not obj.data.materials:
        obj.data.materials.append(make_material(thing["id"], thing["material"]))
    return obj


def to_radians(degrees):
    return (math.radians(degrees[0]), math.radians(degrees[1]), math.radians(degrees[2]))


# ---------------------------------------------------------------- placement

def meshes_of(obj):
    found = []
    if obj.type == "MESH":
        found.append(obj)
    for child in obj.children_recursive:
        if child.type == "MESH":
            found.append(child)
    return found


def bounds(obj):
    """(min corner, max corner) in world space of the object and its descendants."""
    low = Vector((1e9, 1e9, 1e9))
    high = Vector((-1e9, -1e9, -1e9))
    for mesh in meshes_of(obj):
        for corner in mesh.bound_box:
            point = mesh.matrix_world @ Vector(corner)
            for axis in range(3):
                low[axis] = min(low[axis], point[axis])
                high[axis] = max(high[axis], point[axis])
    if low.x > high.x:
        here = obj.matrix_world.translation
        return here - Vector((0.5, 0.5, 0.5)), here + Vector((0.5, 0.5, 0.5))
    return low, high


def extent(obj):
    low, high = bounds(obj)
    return (high.x - low.x, high.y - low.y, high.z - low.z)


def radius(obj):
    size = extent(obj)
    return max(MIN_RADIUS, 0.5 * math.sqrt(size[0] ** 2 + size[1] ** 2 + size[2] ** 2))


def terrain_of(data):
    name = data.get("terrain", "auto")
    if name in TERRAIN:
        return TERRAIN[name]
    if data.get("ground") == "moon":
        return TERRAIN["cratered"]
    return {"hills": HILLS, "hill_scale": HILL_SCALE, "craters": 0, "rocks": ROCKS}


def add_ground(data, objects):
    """Surface under the cast's feet: a detailed patch around them (library texture with its real
    displacement + gentle undulation + scattered library rocks) and a flat plane to the horizon."""
    ground = data.get("ground", "none")
    if ground not in GROUND:
        return
    bpy.context.view_layer.update()
    lowest = 0.0
    for thing in data["objects"]:
        if thing["kind"] not in PLANETS and not thing["parent"]:
            lowest = min(lowest, bounds(objects[thing["id"]])[0].z)
    first = None
    for thing in data["objects"]:
        if first is None and thing["kind"] not in PLANETS and not thing["parent"]:
            first = objects[thing["id"]]
    center = first.matrix_world.translation.copy() if first else Vector((0, 0, 0))
    surface = {"color": GROUND[ground], "metallic": 0, "roughness": 0.95, "emission": 0,
               "alpha": 1, "maps": data.get("ground_maps") or {}, "tile": 1 / GROUND_TILE,
               "share": 0.85}
    look = make_material("ground", surface)
    far_ground(center, lowest - SEAM_DROP, look, ground)
    shape = terrain_of(data)
    craters = crater_field(shape["craters"])
    ground_patch(center, lowest, data.get("ground_maps") or {}, look, shape, craters)
    scatter_rocks(data.get("ground_rocks") or [], center, lowest, look, shape["rocks"], craters)


def ground_patch(center, height, maps, look, shape, craters):
    """Subdivided square around the cast: craters carved in the mesh, then the texture's height
    map and the hills, all fading to flat on the clear walking path (vertex group "open")."""
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=PATCH_CUTS, y_subdivisions=PATCH_CUTS,
                                    size=2 * PATCH_SIZE, location=(center.x, center.y, height))
    patch = bpy.context.object
    patch.name = "ground_near"
    patch.data.materials.append(look)
    carve_craters(patch, craters)
    group = open_ground_group(patch)
    if maps.get("disp"):
        relief = bpy.data.textures.new("ground_relief", "IMAGE")
        relief.image = bpy.data.images.load(maps["disp"], check_existing=True)
        relief.repeat_x = relief.repeat_y = int(2 * PATCH_SIZE / GROUND_TILE)
        modifier = patch.modifiers.new("relief", "DISPLACE")
        modifier.texture = relief
        modifier.texture_coords = "LOCAL"
        modifier.strength = RELIEF
        modifier.mid_level = 0.5
    hills = bpy.data.textures.new("ground_hills", "CLOUDS")
    hills.noise_scale = shape["hill_scale"] / PATCH_SIZE
    modifier = patch.modifiers.new("hills", "DISPLACE")
    modifier.texture = hills
    modifier.texture_coords = "LOCAL"
    modifier.strength = shape["hills"]
    modifier.mid_level = 0.5
    modifier.vertex_group = group.name
    patch.modifiers.new("smooth", "SUBSURF").levels = 0
    bpy.ops.object.shade_smooth()
    return patch


def crater_field(count, seed=11):
    """[(x, y, radius)] in patch coordinates: power-law diameters, kept off the walking path."""
    chance = random.Random(seed)
    low, high = CRATER_DIAMETER
    craters = []
    tries = 0
    while len(craters) < count and tries < count * 20:
        tries += 1
        diameter = min(high, low * chance.random() ** -0.5)
        radius = diameter / 2
        x = chance.uniform(-PATCH_SIZE, PATCH_SIZE)
        y = chance.uniform(-PATCH_SIZE, PATCH_SIZE)
        if abs(x) < CORRIDOR + radius * 1.6:
            continue
        craters.append((x, y, radius))
    return craters


def crater_height(craters, x, y):
    """Height (m) the craters add at a point: bowl, raised rim, ejecta blanket."""
    total = 0.0
    for cx, cy, radius in craters:
        r = math.hypot(x - cx, y - cy) / radius
        rim = 0.08 * radius
        if r < 1:
            total += 0.4 * radius * (r * r - 1) + rim
        elif r < 4:
            total += rim / r ** 3
    return total


def carve_craters(patch, craters):
    """Craters as real geometry (they shade and cast shadows under a low sun)."""
    if not craters:
        return
    import numpy
    mesh = patch.data
    coords = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", coords)
    points = coords.reshape(-1, 3)
    for cx, cy, radius in craters:
        r = numpy.hypot(points[:, 0] - cx, points[:, 1] - cy) / radius
        rim = 0.08 * radius
        inside = r < 1
        outside = (r >= 1) & (r < 4)
        points[inside, 2] += 0.4 * radius * (r[inside] ** 2 - 1) + rim
        points[outside, 2] += rim / r[outside] ** 3
    mesh.vertices.foreach_set("co", points.reshape(-1))
    mesh.update()


def vertex_points(obj):
    import numpy
    coords = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", coords)
    return coords.reshape(-1, 3)


def weight_group(obj, name, weights):
    """Vertex group from per-vertex weights (0-1), written in 11 levels (one call per level)."""
    import numpy
    group = obj.vertex_groups.new(name=name)
    levels = numpy.round(weights * 10).astype(int)
    for level in range(11):
        indices = numpy.nonzero(levels == level)[0].tolist()
        if indices:
            group.add(indices, level / 10, "REPLACE")
    return group


def open_ground_group(patch):
    """Vertex group 0 on the walking path (|x| < CORRIDOR), rising to 1 over CLEAR_RAMP: the
    hills and relief keep the characters' feet on a level floor."""
    import numpy
    xs = numpy.abs(vertex_points(patch)[:, 0])
    return weight_group(patch, "open", numpy.clip((xs - CORRIDOR) / CLEAR_RAMP, 0.0, 1.0))


def far_ground(center, height, look, ground):
    """Ground from the detailed patch to the horizon. A flat plane read as a pale band under a
    low sun (no relief, no shading): this grid swells in broad dips that start past the patch
    (they only go down, so they never cut through it) and bends with the body's curvature."""
    import numpy
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=FAR_CUTS, y_subdivisions=FAR_CUTS,
                                    size=2 * GROUND_SIZE, location=(center.x, center.y, height))
    far = bpy.context.object
    far.name = "ground_far"
    far.data.materials.append(look)
    points = vertex_points(far)
    reach = numpy.hypot(points[:, 0], points[:, 1])
    points[:, 2] -= reach ** 2 / (2 * PLANET_RADIUS_M.get(ground, PLANET_RADIUS_M["earth"]))
    far.data.vertices.foreach_set("co", points.reshape(-1))
    far.data.update()
    group = weight_group(far, "far", numpy.clip((reach - PATCH_SIZE) / PATCH_SIZE, 0.0, 1.0))
    swells = bpy.data.textures.new("ground_swells", "CLOUDS")
    swells.noise_scale = FAR_HILL_SCALE / GROUND_SIZE
    modifier = far.modifiers.new("swells", "DISPLACE")
    modifier.texture = swells
    modifier.texture_coords = "LOCAL"
    modifier.strength = FAR_HILLS
    modifier.mid_level = 1.0  # displacement only downward
    modifier.vertex_group = group.name
    bpy.ops.object.shade_smooth()
    return far


def rock_spot(chance, craters):
    """Half the rocks lie on crater rims (ejecta), the rest anywhere off the path."""
    if craters and chance.random() < 0.5:
        cx, cy, radius = craters[chance.randrange(len(craters))]
        angle = chance.uniform(0, math.tau)
        reach = radius * chance.uniform(1.0, 1.7)
        return cx + math.cos(angle) * reach, cy + math.sin(angle) * reach
    return chance.uniform(-ROCK_REACH, ROCK_REACH), chance.uniform(-ROCK_REACH, ROCK_REACH)


def scatter_rocks(files, center, height, look, count, craters):
    """Library rock shapes around the cast, away from a corridor along the walking line (x near
    the cast), power-law sizes (many pebbles, few boulders), sitting on the crater relief; they
    wear the ground's material (lunar rocks are regolith-grey). One import per model, linked
    copies after that."""
    if not files:
        return
    chance = random.Random(5)
    sources = []
    for path in files:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path)
        meshes = []
        for obj in set(bpy.data.objects) - before:
            if obj.type == "MESH":
                meshes.append(obj)
        if meshes:
            meshes[0].data.materials.clear()
            meshes[0].data.materials.append(look)
            sources.append(meshes[0])
    placed = 0
    tries = 0
    while sources and placed < count and tries < count * 20:
        tries += 1
        x, y = rock_spot(chance, craters)
        if abs(x) < CORRIDOR or abs(x) > PATCH_SIZE or abs(y) > PATCH_SIZE:
            continue
        source = sources[placed % len(sources)]
        rock = source if placed < len(sources) else source.copy()
        if rock is not source:
            bpy.context.collection.objects.link(rock)
        rock.parent = None
        meters = min(ROCK_SIZE[1], ROCK_SIZE[0] * chance.random() ** -0.4)
        size = meters / max(max(source.dimensions), 1e-3)
        rock.scale = (size, size, size * chance.uniform(0.6, 1.0))
        rock.rotation_euler = (0, 0, chance.uniform(0, math.tau))
        ground = height + crater_height(craters, x, y)
        rock.location = (center.x + x, center.y + y, ground - 0.2 * meters)  # partly buried
        placed += 1


def sky_spot(camera, target, distance):
    """Where a sky planet hangs for one camera: along its view, high and to the right."""
    eye = camera.matrix_world.translation.copy()
    view = target.matrix_world.translation - eye
    view.z = 0
    if view.length < 0.01:
        view = Vector((0, 1, 0))
    view.normalize()
    rise = camera.data.angle_y / 2 * SKY_RISE
    aside = camera.data.angle_x / 2 * SKY_ASIDE
    right = view.cross(Vector((0, 0, 1)))
    up = Vector((0, 0, math.tan(rise)))
    return eye + (view + up + right * math.tan(aside)) * distance


def hold_keys(obj):
    """Location keys that jump at the cut instead of gliding between shots."""
    if not obj.animation_data or not obj.animation_data.action:
        return
    for curve in obj.animation_data.action.fcurves:
        if curve.data_path == "location":
            for point in curve.keyframe_points:
                point.interpolation = "CONSTANT"


def sky_planets(data, objects, cameras):
    """On a surface, planets hang in the sky of every shot: re-placed at each cut along that
    shot's camera view, high in the frame, SKY_RADII radii away (a matte painting per shot, so
    the planet is in frame whichever side the camera looks from)."""
    if data.get("ground", "none") not in GROUND or not cameras:
        return
    scene = bpy.context.scene
    for thing in data["objects"]:
        if thing["kind"] not in PLANETS:
            continue
        planet = objects[thing["id"]]
        distance = SKY_RADII * thing["scale"][0]
        for start, camera, target in cameras:
            scene.frame_set(frame(start))
            bpy.context.view_layer.update()
            planet.location = sky_spot(camera, target, distance)
            if len(cameras) > 1:
                planet.keyframe_insert("location", frame=frame(start))
        hold_keys(planet)
    scene.frame_set(frame(cameras[0][0]))


def follow(camera, subject):
    """Tracking shot: the camera keeps its offset from a walking subject (COPY_LOCATION with
    offset), so the subject stays framed while the ground moves under it."""
    base = subject.matrix_world.translation.copy()
    camera.location = camera.location - base
    constraint = camera.constraints.new("COPY_LOCATION")
    constraint.target = subject
    constraint.use_offset = True
    camera.constraints.move(len(camera.constraints) - 1, 0)


def walks_in(data, shot):
    for action in data.get("actions", []):
        inside = shot["start"] <= action["start"] < shot["start"] + shot["seconds"]
        if action["kind"] == "walk" and action["target"] == shot["subject"] and inside:
            return True
    return False


def place_near(data, objects):
    """Semantic placement (Cutscene Agent): `near` + `side` + `distance` instead of coordinates;
    the distance is counted from the anchor's surface."""
    bpy.context.view_layer.update()
    for thing in data["objects"]:
        anchor = objects.get(thing.get("near") or "")
        if anchor is None:
            continue
        side = Vector(SIDES[thing.get("side", "center")])
        gap = thing.get("distance", 2.0)
        if side.length:
            gap += radius(anchor)
        objects[thing["id"]].location = anchor.matrix_world.translation + side * gap
        bpy.context.view_layer.update()


def world_location(thing, by_id):
    """A child's location is an offset from its parent; parents' scale is not inherited."""
    location = list(thing["location"])
    parent = by_id.get(thing["parent"])
    depth = 0
    while parent and depth < 10:
        for axis in range(3):
            location[axis] += parent["location"][axis]
        parent = by_id.get(parent["parent"])
        depth += 1
    return location


def hold_objects(data, objects):
    """Objects with `hold` go in their character's hand (scene3d_hands)."""
    for thing in data["objects"]:
        if thing.get("hold") and thing["parent"] in RIGS:
            hands.hold(thing, objects[thing["id"]])


def attach_children(data, objects):
    by_id = {}
    for thing in data["objects"]:
        by_id[thing["id"]] = thing
    for thing in data["objects"]:
        if thing["parent"] in objects and not thing.get("near"):
            objects[thing["id"]].location = world_location(thing, by_id)
    bpy.context.view_layer.update()
    for thing in data["objects"]:
        if thing["parent"] in objects and not thing.get("hold"):
            child = objects[thing["id"]]
            parent = objects[thing["parent"]]
            child.parent = parent
            child.matrix_parent_inverse = parent.matrix_world.inverted()


# ---------------------------------------------------------------- captions

def new_caption(name, text, look):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = text
    curve.align_x = "CENTER"
    curve.materials.append(look)
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.visible_shadow = False
    return obj


def caption_depth(camera):
    """Just in front of the focused subject: inside the depth of field (a caption 0.3 m from the
    lens is a blur when the focus is 10 m away) and still before the subject."""
    focus = camera.data.dof.focus_object
    if not camera.data.dof.use_dof or focus is None:
        return CAPTION_DEPTH
    bpy.context.view_layer.update()
    distance = (focus.matrix_world.translation - camera.matrix_world.translation).length
    return max(CAPTION_DEPTH, CAPTION_FOCUS_SHARE * distance)


def pin_caption(obj, camera, row):
    """Fixed on screen: a child of the camera, in front of the focused subject, stacked by row."""
    depth = caption_depth(camera)
    for ray in ("visible_shadow", "visible_diffuse", "visible_glossy", "visible_transmission"):
        if hasattr(obj, ray):
            setattr(obj, ray, False)  # seen by the camera only: no shadow, no reflection
    obj.constraints.clear()
    obj.parent = camera
    obj.matrix_parent_inverse.identity()
    obj.rotation_euler = (0, 0, 0)
    obj.scale = (1, 1, 1)
    tall = 2 * depth * math.tan(camera.data.angle_y / 2)
    wide = 2 * depth * math.tan(camera.data.angle_x / 2)
    height = (max(0.12, CAPTION_TOP - row * CAPTION_STEP) - 0.5) * tall
    obj.location = (0, height, -depth)
    bpy.context.view_layer.update()
    size = obj.dimensions
    by_width = CAPTION_WIDTH * wide / max(size.x, 1e-6)
    factor = min(by_width, CAPTION_HEIGHT * tall / max(size.y, 1e-6))
    obj.scale = (factor, factor, factor)


def key_hidden(obj, hidden, time):
    obj.hide_render = hidden
    obj.hide_viewport = hidden
    obj.keyframe_insert("hide_render", frame=frame(time))
    obj.keyframe_insert("hide_viewport", frame=frame(time))


def show_between(obj, start, end):
    """Visible only from `start` to `end` seconds (boolean keys hold until the next key)."""
    if start > 0:
        key_hidden(obj, True, 0)
    key_hidden(obj, False, start)
    key_hidden(obj, True, end)


# ---------------------------------------------------------------- shots

def aim_point(subject, framing):
    """What the camera looks at: the head for a close shot of a character, the chest for a detail,
    the center of the subject otherwise. Returns (anchor object, local offset)."""
    rig = RIGS.get(subject.name)
    if rig and framing == "close":
        if rig.get("head"):
            return rig["head"], (0, 0, 0)
        return rig["joints"]["neck"], (0, 0, 0.15)
    if rig and framing == "detail":
        return rig["root"], rig.get("tear_at") or actions.TEAR_AT
    low, high = bounds(subject)
    center = (low + high) / 2
    return subject, tuple(subject.matrix_world.inverted() @ center)


def union_bounds(subject, scenery):
    """Bounds of the subject plus the nearby scenery, for establishing (wide) shots."""
    low, high = bounds(subject)
    here = subject.matrix_world.translation
    for other in scenery:
        if (other.matrix_world.translation - here).length > SCENERY_REACH:
            continue
        other_low, other_high = bounds(other)
        for axis in range(3):
            low[axis] = min(low[axis], other_low[axis])
            high[axis] = max(high[axis], other_high[axis])
    return low, high


def shot_camera(number, shot, subject, has_captions, scenery):
    data = bpy.data.cameras.new(f"camera_{number}")
    data.lens = LOOK.get("lens", LENS)
    data.clip_end = 60000  # sky planets sit SKY_RADII radii away
    data.clip_start = 0.05
    camera = bpy.data.objects.new(f"camera_{number}", data)
    bpy.context.collection.objects.link(camera)
    anchor, offset = aim_point(subject, shot["framing"])
    size = radius(subject)
    if shot["framing"] not in ("wide", "medium"):
        size = min(0.5, size)  # a face-sized close-up, or the whole object when it is smaller
    if shot["framing"] == "wide" and scenery:
        low, high = union_bounds(subject, scenery)
        offset = tuple(subject.matrix_world.inverted() @ ((low + high) / 2))
        anchor = subject
        size = max(size, 0.5 * (high - low).length)
    target = empty(f"target_{number}", anchor, offset)
    focus = empty(f"focus_{number}", anchor, offset)  # the subject, before caption room moves aim
    data.dof.use_dof = True
    data.dof.focus_object = focus
    data.dof.aperture_fstop = F_STOP[shot["framing"]]
    bpy.context.view_layer.update()
    aim = target.matrix_world.translation.copy()
    half = math.tan(data.angle_y / 2)
    distance = max(size * 1.2, size * FRAMING[shot["framing"]] / half)  # never inside it
    turn, tilt = ANGLES[shot["angle"]]
    heading = math.radians(turn) + subject.matrix_world.to_euler().z
    flat = Vector((math.sin(heading), -math.cos(heading), 0))
    direction = flat * math.cos(math.radians(tilt)) + Vector((0, 0, math.sin(math.radians(tilt))))
    camera.location = aim + direction * distance
    if has_captions:
        target.location.z += CAPTION_ROOM * 2 * distance * half
    constraint = camera.constraints.new("TRACK_TO")
    constraint.target = target
    return camera, target


ROOM_MARGIN = 0.4  # meters the camera keeps from a set's walls and ceiling
EYE_OVER_GROUND = 1.0  # meters: a low angle on a ground (with HILLS) never starts under it


def keep_above_ground(camera, data):
    """A low wide shot places the camera metres under the floor (a black frame): on a ground it
    rises to EYE_OVER_GROUND and still looks up at the subject."""
    if data.get("ground", "none") != "none":
        camera.location.z = max(camera.location.z, EYE_OVER_GROUND)


def stay_inside(camera, data):
    """In an interior the camera stays in the room, like on a set (a wide shot gets wider by the
    lens, not by leaving the room)."""
    for thing in data["objects"]:
        if thing["kind"] != "room" or not thing.get("room"):
            continue
        width, depth, height = thing["room"]["size"]
        place = camera.location
        place.x = max(-width / 2 + ROOM_MARGIN, min(width / 2 - ROOM_MARGIN, place.x))
        place.y = max(-depth / 2 + ROOM_MARGIN, min(depth / 2 - ROOM_MARGIN, place.y))
        place.z = max(0.3, min(height - ROOM_MARGIN, place.z))


def build_shots(scene, data, objects):
    plain = {"color": [0.8, 0.8, 0.8], "metallic": 0, "roughness": 0.5, "emission": 0, "alpha": 1}
    look = make_material("caption", label_material(plain))
    cameras = []
    for number, shot in enumerate(data["shots"]):
        subject = objects[shot["subject"]]
        scenery = []
        for thing in data["objects"]:
            top = not thing["parent"] and thing["kind"] not in PLANETS + ("text", "room")
            if top and thing["id"] != shot["subject"]:
                scenery.append(objects[thing["id"]])
        scene.frame_set(frame(shot["start"]))
        camera, target = shot_camera(number, shot, subject, bool(shot["captions"]), scenery)
        if data.get("backdrop"):
            camera.data.dof.aperture_fstop = PRODUCT_F_STOP
        stay_inside(camera, data)
        keep_above_ground(camera, data)
        start = shot["start"]
        end = start + shot["seconds"]
        marker = scene.timeline_markers.new(f"shot_{number}", frame=frame(start))
        marker.camera = camera
        if walks_in(data, shot):
            follow(camera, subject)
        else:
            actions.camera_move(camera, target, shot["move"], start, end)
        for row, text in enumerate(shot["captions"]):
            caption = new_caption(f"caption_{number}_{row}", text, look)
            pin_caption(caption, camera, row)
            show_between(caption, start, end)
        cameras.append((start, camera, target))
    scene.camera = cameras[0][1]
    return cameras


SOFTBOXES = (  # offset (in object radii), size, strength: top, key from the front-left, rim
    ((0, 0, 4), 5, 4.0),
    ((-3, -2.5, 2), 3, 3.0),
    ((3, 3, 1.5), 2, 2.0),
)
MIRROR_BOX = (3.0, 6.0, 0.9)  # distance and size (radii), strength of the panel a flat mirror shows
ELECTRONIC = ("wafer", "die", "chip", "transistor")


def watching_camera(scene, obj, cameras):
    """Eye position of the shot that frames `obj` (the first shot when none does)."""
    chosen = cameras[0]
    for entry in cameras:
        if entry[2] == obj:
            chosen = entry
            break
    scene.frame_set(frame(chosen[0]))
    return chosen[1].matrix_world.translation.copy()


def softboxes(scene, data, objects, cameras):
    """Large emitting panels around each product, seen only in reflections (not by the camera,
    no shadows): what makes polished silicon and metal read as bright, like studio photos. A flat
    mirror (wafer, die) only shows what lies along the camera's reflected ray: one panel goes
    there."""
    for thing in data["objects"]:
        if thing["kind"] not in ELECTRONIC:
            continue
        obj = objects[thing["id"]]
        center = obj.matrix_world.translation.copy()
        size = max(extent(obj)) / 2 or 0.5
        eye = watching_camera(scene, obj, cameras) - center
        mirrored = Vector((-eye.x, -eye.y, abs(eye.z))).normalized()
        distance, width, strength = MIRROR_BOX
        panels = [(mirrored * distance, width, strength)]
        for offset, side, light in SOFTBOXES:
            panels.append((Vector(offset), side, light))
        for number, (offset, side, light) in enumerate(panels):
            add_softbox(f"{thing['id']}_softbox_{number}", center, offset * size, side * size,
                        light)
        # EEVEE traces reflections in screen space: a sphere probe captures the off-screen
        # panels so the mirror can show them
        bpy.ops.object.lightprobe_add(type="SPHERE", location=center)
        probe = bpy.context.object
        probe.name = thing["id"] + "_reflections"
        probe.data.influence_distance = size * 2.5
        probe.data.clip_start = size * 0.05


def falloff(material):
    """Softbox diffusion: bright center fading to the edges (a mirror shows the gradient)."""
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    coordinates = nodes.new("ShaderNodeTexCoord")
    gradient = nodes.new("ShaderNodeTexGradient")
    gradient.gradient_type = "SPHERICAL"
    links.new(coordinates.outputs["Object"], gradient.inputs["Vector"])
    links.new(gradient.outputs["Color"], nodes["Principled BSDF"].inputs["Emission Color"])


def add_softbox(name, center, offset, width, strength):
    bpy.ops.mesh.primitive_plane_add(size=width)
    panel = bpy.context.object
    panel.name = name
    panel.location = center + offset
    panel.rotation_euler = (center - panel.location).to_track_quat("-Z", "Y").to_euler()
    glow = bpy.data.materials.new(panel.name)
    glow.use_nodes = True
    shader = glow.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (0, 0, 0, 1)
    shader.inputs["Emission Color"].default_value = (1, 1, 1, 1)
    shader.inputs["Emission Strength"].default_value = strength
    falloff(glow)
    panel.data.materials.append(glow)
    panel.visible_camera = False
    panel.visible_shadow = False
    return panel


def key_energy(light, energy, time):
    light.energy = energy
    light.keyframe_insert("energy", frame=frame(time))


def light_rig(number, eye, aim, target, rig):
    """Three-point light for one shot, placed from what its camera sees (not from world axes):
    key from the camera's front-left and above, rim from behind the subject, soft fill. `area`:
    soft area lights, as the reference character projects light (blend_study: 60% of their
    lights); otherwise suns (space, the Moon: one hard source, no air). `rig`: LIGHTING entry."""
    view = (aim - eye).normalized()
    right = view.cross(Vector((0, 0, 1)))
    if right.length < 0.01:
        right = Vector((1, 0, 0))
    right.normalize()
    up = right.cross(view)
    setup = (("key", -view * 5 - right * 4 + up * 2),
             ("rim", view * 6 + right * 3 + up * 3),
             ("fill", -view * 5 + right * 4 - up))
    lights = []
    for name, offset in setup:
        energy = rig[name]
        if rig["area"]:
            light = bpy.data.lights.new(f"{name}_{number}", type="AREA")
            light.size = AREA_SHARE * offset.length
            energy = energy * math.pi * offset.length ** 2  # same light on the subject as the sun
        else:
            light = bpy.data.lights.new(f"{name}_{number}", type="SUN")
            light.angle = math.radians(rig["spread"])
        light.color = rig[name + "_color"]
        obj = bpy.data.objects.new(f"{name}_{number}", light)
        bpy.context.collection.objects.link(obj)
        obj.location = aim + offset
        constraint = obj.constraints.new("TRACK_TO")
        constraint.target = target
        lights.append((light, energy))
    return lights


def fixed_sun(scene, data, cameras):
    """On a surface there is one sun for the whole video (shadows keep their direction across
    cuts): placed once from the first shot's view, low (long shadows), not following anything."""
    start, camera, target = cameras[0]
    scene.frame_set(frame(start))
    eye = camera.matrix_world.translation.copy()
    aim = target.matrix_world.translation.copy()
    view = aim - eye
    view.z = 0
    if view.length < 0.01:
        view = Vector((0, 1, 0))
    view.normalize()
    right = view.cross(Vector((0, 0, 1))).normalized()
    rig = lighting_of(data)
    toward = (-view * 0.8 - right * 0.6).normalized()  # from the camera's front-left
    setup = (("sun", toward, rig["elevation"], rig["key"], rig["spread"], rig["key_color"]),
             ("sky_fill", -toward, 40, rig["fill"], 10, rig["fill_color"]))
    if rig is not LIGHTING["moon_sun"]:  # in air, a back light separates the subject
        setup += (("sun_rim", view, max(10, rig["elevation"]), rig["rim"] * 0.5, rig["spread"],
                   rig["rim_color"]),)
    for name, side, elevation, energy, spread, color in setup:
        light = bpy.data.lights.new(name, type="SUN")
        light.energy = energy
        light.angle = math.radians(spread)
        light.color = color
        obj = bpy.data.objects.new(name, light)
        bpy.context.collection.objects.link(obj)
        lift = math.radians(elevation)
        source = side * math.cos(lift) + Vector((0, 0, math.sin(lift)))
        obj.rotation_euler = (-source).to_track_quat("-Z", "Y").to_euler()


def shot_lights(scene, data, cameras):
    """Each shot lights only while it is on screen (constant keys switch them at the cut); on a
    surface, one fixed sun instead (`fixed_sun`)."""
    if data.get("ground", "none") in GROUND:
        fixed_sun(scene, data, cameras)
        return
    edit = bpy.context.preferences.edit
    previous = edit.keyframe_new_interpolation_type
    edit.keyframe_new_interpolation_type = "CONSTANT"
    for number, (start, camera, target) in enumerate(cameras):
        end = start + data["shots"][number]["seconds"]
        scene.frame_set(frame(start))
        eye = camera.matrix_world.translation.copy()
        aim = target.matrix_world.translation.copy()
        for light, energy in light_rig(number, eye, aim, target, lighting_of(data)):
            if start > 0:
                key_energy(light, 0.0, 0)
            key_energy(light, energy, start)
            key_energy(light, 0.0, end)
    edit.keyframe_new_interpolation_type = previous


# ---------------------------------------------------------------- legacy single camera

def add_light(index, data):
    light = bpy.data.lights.new(f"light_{index}", type=data["kind"].upper())
    light.energy = data["energy"]
    light.color = data["color"]
    obj = bpy.data.objects.new(f"light_{index}", light)
    obj.location = data["location"]
    if MIRRORED["y"]:
        obj.location.y = -obj.location.y
    bpy.context.collection.objects.link(obj)
    if data["kind"] in ("sun", "spot", "area"):
        constraint = obj.constraints.new("TRACK_TO")
        constraint.target = bpy.data.objects.get("camera_target")


def steady_location(eye, target, front):
    """Keeps the model's direction but at most MAX_TILT degrees up or down, on the side a
    character faces (-y) when `front`, so the subject is seen from the front and not from above."""
    offset = eye - target
    distance = max(offset.length, 2.0)
    flat = Vector((offset.x, offset.y, 0))
    if flat.length < 0.1:
        flat = Vector((0, -1, 0))
    if front and flat.y > 0:
        flat.y = -flat.y
        MIRRORED["y"] = True
    flat.normalize()
    tilt = math.atan2(offset.z, max(Vector((offset.x, offset.y)).length, 0.01))
    limit = math.radians(MAX_TILT)
    tilt = max(-limit, min(limit, tilt))
    direction = flat * math.cos(tilt) + Vector((0, 0, math.sin(tilt)))
    return target + direction * distance


def add_camera(scene, data, objects):
    target = empty("camera_target")
    if data["look_at"] in objects:
        target.location = objects[data["look_at"]].location
    camera_data = bpy.data.cameras.new("camera")
    camera_data.lens = data["lens"]
    camera = bpy.data.objects.new("camera", camera_data)
    front = data["look_at"] in RIGS
    camera.location = steady_location(Vector(data["location"]), target.location, front)
    bpy.context.collection.objects.link(camera)
    constraint = camera.constraints.new("TRACK_TO")
    constraint.target = target
    scene.camera = camera
    return camera, target


def add_fill_light(data, camera, target):
    """Soft light from the camera side, so the side away from the key light is not pure black."""
    total = 0.0
    for light in data["lights"]:
        total += light["energy"] if light["kind"] == "sun" else light["energy"] / 100
    fill = bpy.data.lights.new("fill", type="SUN")
    fill.energy = max(0.5, total * FILL_SHARE)
    obj = bpy.data.objects.new("fill", fill)
    obj.location = camera.location
    bpy.context.collection.objects.link(obj)
    constraint = obj.constraints.new("TRACK_TO")
    constraint.target = target


def apply_key(obj, key):
    time = key["time"]
    value = key["value"]
    prop = key["property"]
    if prop == "location":
        actions.key_location(obj, value, time)
    elif prop == "rotation":
        actions.key_rotation(obj, value, time)
    elif prop == "scale":
        actions.key_scale(obj, value if len(value) == 3 else [value[0]] * 3, time)
    elif prop == "visible":
        key_hidden(obj, value[0] < 0.5, time)
    elif obj.active_material:
        shader = obj.active_material.node_tree.nodes["Principled BSDF"]
        if prop == "color" and len(value) == 3:
            shader.inputs["Base Color"].default_value = (*value, 1)
            shader.inputs["Base Color"].keyframe_insert("default_value", frame=frame(time))
        if prop == "emission":
            shader.inputs["Emission Strength"].default_value = value[0]
            shader.inputs["Emission Strength"].keyframe_insert("default_value", frame=frame(time))


def build_single(scene, data, objects):
    camera, target = add_camera(scene, data["camera"], objects)
    row = 0
    for thing in data["objects"]:
        if thing["kind"] == "text":
            pin_caption(objects[thing["id"]], camera, row)
            row += 1
    for index, light in enumerate(data["lights"]):
        add_light(index, light)
    add_fill_light(data, camera, target)
    return [(0.0, camera, target)]


# ---------------------------------------------------------------- build and render

def build(data):
    scene = reset_scene(data)
    setup_world(scene, data)
    objects = {}
    for thing in data["objects"]:
        objects[thing["id"]] = add_object(thing)
    place_near(data, objects)
    attach_children(data, objects)
    hold_objects(data, objects)
    add_ground(data, objects)
    labels = set()
    for thing in data["objects"]:
        if thing["kind"] == "text":
            labels.add(thing["id"])
    gravity = "moon" if data.get("ground") == "moon" else "earth"
    cast_actions = []
    camera_actions = []
    handovers = []
    gazes = []
    for action in data.get("actions", []):
        if action["kind"] in actions.CAMERA_ACTIONS:
            camera_actions.append(action)
        elif action["kind"] == "hand_over":
            handovers.append(action)
        elif action["kind"] == "look_at":
            gazes.append(action)  # after the sky: a planet's place depends on the shot's camera
        else:
            cast_actions.append(action)
    # the cast moves first: each shot's camera is then placed where its subject really is
    actions.apply_actions(cast_actions, objects, [], gravity)
    for action in handovers:
        hands.hand_over(action, data, objects)
    if data.get("shots"):
        cameras = build_shots(scene, data, objects)
        sky_planets(data, objects, cameras)
        actions.apply_actions(gazes, objects, cameras, gravity)
        aim_sky(scene, cameras)
        shot_lights(scene, data, cameras)
        if data.get("backdrop"):
            softboxes(scene, data, objects, cameras)
    else:
        cameras = build_single(scene, data, objects)
    for key in data["keys"]:
        if key["target"] not in labels or key["property"] in TEXT_KEYS:
            apply_key(objects[key["target"]], key)
    actions.apply_actions(camera_actions, objects, cameras, gravity)
    preflight(scene)
    scene.frame_set(1)
    return scene


def preflight(scene):
    """The problems that recur in the reference projects (blend_study), checked before render:
    a modifier on in the viewport but off in the render is switched on (imported models ship
    that way); the rest is reported: missing textures, mirrored or stretched meshes with
    modifiers, meshes too heavy for the GPU, no camera."""
    found = {}
    for obj in scene.objects:
        for modifier in obj.modifiers:
            if modifier.show_viewport and not modifier.show_render:
                modifier.show_render = True
                found["modifier_render_switched_on"] = found.get(
                    "modifier_render_switched_on", 0) + 1
        if obj.type != "MESH":
            continue
        if min(obj.scale) < 0:
            found["negative_scale"] = found.get("negative_scale", 0) + 1
        uneven = max(obj.scale) - min(obj.scale) > 1e-3
        if uneven and obj.modifiers:
            found["unapplied_scale_with_modifiers"] = found.get(
                "unapplied_scale_with_modifiers", 0) + 1
        if len(obj.data.polygons) > HEAVY_MESH:
            found["heavy_meshes"] = found.get("heavy_meshes", 0) + 1
    for image in bpy.data.images:
        if image.source != "FILE" or image.packed_file:
            continue
        if not os.path.exists(bpy.path.abspath(image.filepath)):
            found["missing_textures"] = found.get("missing_textures", 0) + 1
    if scene.camera is None:
        found["no_camera"] = 1
    if found:
        parts = []
        for name, count in found.items():
            parts.append(f"{name} {count}")
        print("  preflight: " + ", ".join(parts))


def still_frames(scene, data):
    if not data.get("shots"):
        return [scene.frame_start, (scene.frame_start + scene.frame_end) // 2, scene.frame_end]
    frames = []
    for shot in data["shots"]:
        frames.append(frame(shot["start"] + shot["seconds"] * 0.6))
    return frames


def render_stills(scene, data, folder):
    for number, still in enumerate(still_frames(scene, data)):
        scene.frame_set(still)
        scene.render.filepath = f"{folder}/check_{number:02d}.png"
        bpy.ops.render.render(write_still=True)


CYCLES_SAMPLES = int(os.environ.get("SCENE3D_SAMPLES", "96"))  # adaptive, then denoised
GPU_KINDS = ("OPTIX", "CUDA", "HIP", "ONEAPI")


def enable_gpu():
    """Turns on the first GPU backend Cycles finds; False when there is none."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in GPU_KINDS:
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        found = False
        for device in prefs.devices:
            device.use = device.type == kind
            found = found or device.use
        if found:
            return kind
    return ""


def cycles_look(scene):
    """The reference projects render in Cycles (82 of 88, median 512 samples): path-traced
    bounce light, soft contact shadows and true reflections. On the GPU with adaptive sampling
    and the denoiser it costs seconds a frame; without a GPU the video stays in Eevee."""
    kind = enable_gpu()
    if not kind:
        print("scene3d: no GPU for Cycles, video stays in Eevee")
        return
    scene.render.engine = "CYCLES"
    cycles = scene.cycles
    cycles.device = "GPU"
    cycles.samples = CYCLES_SAMPLES
    cycles.use_adaptive_sampling = True
    cycles.adaptive_threshold = 0.02
    cycles.use_denoising = True
    cycles.denoiser = "OPTIX" if kind == "OPTIX" else "OPENIMAGEDENOISE"
    cycles.max_bounces = 8
    cycles.caustics_reflective = False
    cycles.caustics_refractive = False
    scene.render.use_persistent_data = True  # BVH and textures kept between frames
    print(f"scene3d: Cycles on {kind}, {CYCLES_SAMPLES} samples")


def render_video(scene, output):
    cycles_look(scene)
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.filepath = output
    bpy.ops.render.render(animation=True)


def main():
    data, mode, output = arguments()
    scene = build(data)
    if mode == "stills":
        render_stills(scene, data, output)
    else:
        render_video(scene, output)


main()
