"""Ready assets for the Blender runner (SceneCraft / 3D-GPT: the LLM places and directs library
assets instead of modelling them). Runs inside Blender, imported by `scene3d_runner.py`.

- astronaut: articulated figure; RIGS[id] keeps its joints (empties at shoulders, elbows, hips,
  knees and neck) so actions can pose it. Origin at the body center, facing -y, about 2 m tall.
- earth, moon: planets of radius 1 (the object's scale sets the size), procedural surface.
- station: a small space station (modules, truss and solar panels), about 6 m wide.
"""
import math

import bpy
from mathutils import Euler, Vector

SMOOTH = {"sphere", "cylinder", "cone", "torus"}
PRIMITIVES = {
    "sphere": lambda: bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24),
    "cube": lambda: bpy.ops.mesh.primitive_cube_add(),
    "cylinder": lambda: bpy.ops.mesh.primitive_cylinder_add(vertices=48),
    "cone": lambda: bpy.ops.mesh.primitive_cone_add(vertices=48),
    "torus": lambda: bpy.ops.mesh.primitive_torus_add(),
    "plane": lambda: bpy.ops.mesh.primitive_plane_add(),
}
FINISHES = {
    "visor": {"color": [0.85, 0.6, 0.15], "metallic": 1.0, "roughness": 0.12, "emission": 0.0,
              "alpha": 1.0},
    "detail": {"color": [0.25, 0.27, 0.3], "metallic": 0.4, "roughness": 0.4, "emission": 0.0,
               "alpha": 1.0},
    "panel": {"color": [0.05, 0.12, 0.35], "metallic": 0.8, "roughness": 0.25, "emission": 0.0,
              "alpha": 1.0},
    "metal": {"color": [0.75, 0.75, 0.72], "metallic": 0.9, "roughness": 0.3, "emission": 0.0,
              "alpha": 1.0},
}
# Astronaut skeleton: joint, parent joint ("" = body root), location relative to the parent.
JOINT_TREE = [
    ("neck", "", (0, 0, 0.62)),
    ("shoulder_l", "", (-0.44, 0, 0.5)), ("elbow_l", "shoulder_l", (0, 0, -0.42)),
    ("shoulder_r", "", (0.44, 0, 0.5)), ("elbow_r", "shoulder_r", (0, 0, -0.42)),
    ("hip_l", "", (-0.16, 0, -0.2)), ("knee_l", "hip_l", (0, 0, -0.42)),
    ("hip_r", "", (0.16, 0, -0.2)), ("knee_r", "hip_r", (0, 0, -0.42)),
]
# Astronaut parts: name, primitive, joint it hangs from, location, scale, finish, rounded.
BODY = [
    ("torso", "cube", "", (0, 0, 0.2), (0.34, 0.22, 0.4), "suit", True),
    ("chest_box", "cube", "", (0, -0.24, 0.3), (0.14, 0.04, 0.09), "detail", True),
    ("backpack", "cube", "", (0, 0.33, 0.25), (0.3, 0.12, 0.36), "suit", True),
    ("helmet", "sphere", "neck", (0, 0, 0.22), (0.27, 0.27, 0.27), "suit", False),
    ("visor", "sphere", "neck", (0, -0.12, 0.23), (0.2, 0.16, 0.15), "visor", False),
    ("collar", "torus", "neck", (0, 0, -0.02), (0.22, 0.22, 0.22), "detail", False),
    ("upper_arm_l", "cylinder", "shoulder_l", (0, 0, -0.2), (0.1, 0.1, 0.2), "suit", False),
    ("forearm_l", "cylinder", "elbow_l", (0, 0, -0.17), (0.09, 0.09, 0.17), "suit", False),
    ("glove_l", "sphere", "elbow_l", (0, 0, -0.38), (0.1, 0.1, 0.11), "detail", False),
    ("upper_arm_r", "cylinder", "shoulder_r", (0, 0, -0.2), (0.1, 0.1, 0.2), "suit", False),
    ("forearm_r", "cylinder", "elbow_r", (0, 0, -0.17), (0.09, 0.09, 0.17), "suit", False),
    ("glove_r", "sphere", "elbow_r", (0, 0, -0.38), (0.1, 0.1, 0.11), "detail", False),
    ("thigh_l", "cylinder", "hip_l", (0, 0, -0.2), (0.13, 0.13, 0.2), "suit", False),
    ("shin_l", "cylinder", "knee_l", (0, 0, -0.17), (0.12, 0.12, 0.17), "suit", False),
    ("boot_l", "cube", "knee_l", (0, -0.04, -0.37), (0.13, 0.17, 0.07), "detail", True),
    ("thigh_r", "cylinder", "hip_r", (0, 0, -0.2), (0.13, 0.13, 0.2), "suit", False),
    ("shin_r", "cylinder", "knee_r", (0, 0, -0.17), (0.12, 0.12, 0.17), "suit", False),
    ("boot_r", "cube", "knee_r", (0, -0.04, -0.37), (0.13, 0.17, 0.07), "detail", True),
]
TEXTURE_SHARE = 0.35  # the library texture adds surface detail; the planned color stays dominant
RIGS = {}  # astronaut id -> {"root": object, "joints": {name: empty}, "rest": {name: degrees}}


# Finishes the local LLM picks by name ("finish" in a material): the engine turns each into a
# layered shader like the reference projects' (~17 nodes, bump on every surface). Values:
# Principled inputs, then the bump: (noise scale, stretch along z, strength); color None = keep.
FINISHES = {
    "fabric": {"inputs": {"Roughness": 0.8, "Sheen Weight": 0.4, "Sheen Roughness": 0.5},
               "bump": (120.0, 1.0, 0.25), "color": None},
    "plastic": {"inputs": {"Roughness": 0.35, "Coat Weight": 0.2},
                "bump": (40.0, 1.0, 0.03), "color": None},
    "brushed_metal": {"inputs": {"Metallic": 1.0, "Roughness": 0.3, "Anisotropic": 0.7},
                      "bump": (60.0, 40.0, 0.08), "color": None},
    "polished_metal": {"inputs": {"Metallic": 1.0, "Roughness": 0.06},
                       "bump": (8.0, 1.0, 0.01), "color": None},
    "gold": {"inputs": {"Metallic": 1.0, "Roughness": 0.15},
             "bump": (8.0, 1.0, 0.01), "color": (1.0, 0.766, 0.336)},
    "glass": {"inputs": {"Roughness": 0.02, "Transmission Weight": 1.0, "IOR": 1.45},
              "bump": None, "color": None},
    "rubber": {"inputs": {"Roughness": 0.85}, "bump": (90.0, 1.0, 0.12), "color": None},
    "rock": {"inputs": {"Roughness": 0.92}, "bump": (6.0, 1.0, 0.6), "color": None},
    "paint": {"inputs": {"Roughness": 0.4, "Coat Weight": 0.7, "Coat Roughness": 0.05},
              "bump": (25.0, 1.0, 0.02), "color": None},
}


def apply_finish(material, finish):
    """Shader inputs and a procedural bump of a named finish (unknown names change nothing)."""
    preset = FINISHES.get(finish)
    if preset is None:
        return
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes["Principled BSDF"]
    for name, value in preset["inputs"].items():
        if name in shader.inputs:
            shader.inputs[name].default_value = value
    if preset["color"] is not None:
        shader.inputs["Base Color"].default_value = (*preset["color"], 1)
    if preset["bump"] is None:
        return
    scale, stretch, strength = preset["bump"]
    coordinates = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.0, 1.0, stretch)
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 8.0
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    links.new(coordinates.outputs["Object"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])


def make_material(name, data):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*data["color"], 1)
    shader.inputs["Metallic"].default_value = data["metallic"]
    shader.inputs["Roughness"].default_value = data["roughness"]
    shader.inputs["Emission Color"].default_value = (*data["color"], 1)
    shader.inputs["Emission Strength"].default_value = data["emission"]
    shader.inputs["Alpha"].default_value = data["alpha"]
    if data.get("maps"):
        add_maps(material, data["maps"], data.get("tile", 2), data.get("share", TEXTURE_SHARE))
    if data.get("finish"):
        apply_finish(material, data["finish"])
    return material


def image_node(nodes, links, coordinates, path, color):
    node = nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(path, check_existing=True)
    node.image.colorspace_settings.name = "sRGB" if color else "Non-Color"
    node.projection = "BOX"
    node.projection_blend = 0.25
    links.new(coordinates.outputs["Vector"], node.inputs["Vector"])
    return node


def add_maps(material, maps, tile=2, share=TEXTURE_SHARE):
    """PBR maps from the asset library (Make-it-Real / MaPa: pick a ready material, not paint one).
    Box projection on object coordinates, so primitives and prefabs need no UV unwrapping."""
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes["Principled BSDF"]
    coordinates = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (tile, tile, tile)
    links.new(coordinates.outputs["Object"], mapping.inputs["Vector"])
    if maps.get("diff"):
        base = image_node(nodes, links, mapping, maps["diff"], True)
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["Factor"].default_value = share
        mix.inputs["A"].default_value = shader.inputs["Base Color"].default_value
        links.new(base.outputs["Color"], mix.inputs["B"])
        links.new(mix.outputs["Result"], shader.inputs["Base Color"])
    if maps.get("rough"):
        rough = image_node(nodes, links, mapping, maps["rough"], False)
        links.new(rough.outputs["Color"], shader.inputs["Roughness"])
    if maps.get("nor"):
        normal = image_node(nodes, links, mapping, maps["nor"], False)
        bump = nodes.new("ShaderNodeNormalMap")
        links.new(normal.outputs["Color"], bump.inputs["Color"])
        links.new(bump.outputs["Normal"], shader.inputs["Normal"])


def empty(name, parent=None, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.location = location
    return obj


def part(name, kind, parent, location, scale, material, rounded=False):
    """A primitive placed in its parent's local space (parent scale and rotation are inherited)."""
    PRIMITIVES[kind]()
    obj = bpy.context.object
    if kind in SMOOTH:
        bpy.ops.object.shade_smooth()
    obj.name = name
    obj.parent = parent
    obj.location = location
    obj.scale = scale
    obj.data.materials.append(material)
    if rounded:
        bevel = obj.modifiers.new("bevel", "BEVEL")
        bevel.width = 0.06
        bevel.segments = 4
        bevel.affect = "EDGES"
    return obj


def finish(owner, name):
    return make_material(owner + "_" + name, FINISHES[name])


class BoneJoint:
    """A pose bone that takes the primitive joints' angles: X bends the limb forward/back, Y swings
    it sideways, Z twists it (world-like axes); `axes` maps them to the bone's own axes."""

    def __init__(self, bone, axes):
        self.bone = bone
        self.axes = axes
        bone.rotation_mode = "XYZ"

    @property
    def rotation_euler(self):
        return self.bone.rotation_euler

    @rotation_euler.setter
    def rotation_euler(self, angles):
        values = []
        for index, sign in self.axes:
            values.append(sign * angles[index])
        self.bone.rotation_euler = values

    def keyframe_insert(self, data_path, frame):
        self.bone.keyframe_insert(data_path, frame=frame)


LIMB_AXES = ((0, 1), (2, -1), (1, 1))  # bone pointing down: (x, -z, y)
NECK_AXES = ((0, 1), (2, 1), (1, -1))  # bone pointing up: (x, z, -y)
VISOR_GOLD = (1.0, 0.71, 0.29, 1)


def rigged_astronaut(thing):
    """NASA EMU astronaut rigged by `scene3d_rig.py` (thing["rig_file"])."""
    with bpy.data.libraries.load(thing["rig_file"]) as (source, target):
        target.objects = ["astronaut_rig", "astronaut_body"]
    rig, body = target.objects
    for obj in (rig, body):
        bpy.context.collection.objects.link(obj)
        obj.name = thing["id"] + "_" + obj.name
    root = empty(thing["id"])
    rig.parent = root
    gold_visor(body)
    suit_fabric(body)  # no subdivision/smoothing: the scan's triangles are not welded (they split)
    joints = {}
    for bone in rig.pose.bones:
        if bone.name != "pelvis":
            axes = NECK_AXES if bone.name == "neck" else LIMB_AXES
            joints[bone.name] = BoneJoint(bone, axes)
    head = empty(thing["id"] + "_head", None, (0, 0, 0))
    head.parent = rig
    head.parent_type = "BONE"
    head.parent_bone = "neck"
    head.location = (0, -rig.data.bones["neck"].length * 0.45, 0)  # helmet center (from the tail)
    RIGS[thing["id"]] = {"root": root, "joints": joints, "head": head,
                         "tear_at": chest_front(body),
                         "hands": {"right": (rig, "elbow_l", 0.1), "left": (rig, "elbow_r", 0.1)}}
    return root


# MakeHuman "game_engine" bones for the motion joints. The motion's "_l" joints sit at -x (screen
# left, like the primitive astronaut); a MakeHuman character faces -y, so its own right is at -x.
PERSON_BONES = {"shoulder_l": "upperarm_r", "elbow_l": "lowerarm_r", "hip_l": "thigh_r",
                "knee_l": "calf_r", "shoulder_r": "upperarm_l", "elbow_r": "lowerarm_l",
                "hip_r": "thigh_l", "knee_r": "calf_l", "neck": "neck_01"}
DOWN = Vector((0, 0, -1))


class PersonJoint:
    """A pose bone driven like a primitive joint: the angles rotate it about the armature's axes
    (x forward/back, y sideways, z twist), after a base rotation that turns MakeHuman's A-pose
    into the motion's rest (arms hanging down)."""

    def __init__(self, bone, base):
        self.bone = bone
        self.base = base
        self.rest = bone.bone.matrix_local.to_quaternion()
        self.angles = Euler((0, 0, 0))
        bone.rotation_mode = "QUATERNION"
        self.rotation_euler = (0, 0, 0)

    @property
    def rotation_euler(self):
        return self.angles

    @rotation_euler.setter
    def rotation_euler(self, angles):
        self.angles = Euler(angles)
        total = self.angles.to_quaternion() @ self.base
        self.bone.rotation_quaternion = self.rest.inverted() @ total @ self.rest

    def keyframe_insert(self, data_path, frame):
        self.bone.keyframe_insert("rotation_quaternion", frame=frame)


def hanging(bone, parent_base):
    """Base rotation (armature space) that points `bone` straight down under its posed parent."""
    if not bone.name.startswith(("upperarm", "lowerarm")):
        return Euler((0, 0, 0)).to_quaternion()
    along = bone.bone.tail_local - bone.bone.head_local
    return along.rotation_difference(parent_base.inverted() @ DOWN)


def smooth_deformation(obj):
    """What the reference character files stack after the armature (blend_study): Corrective
    Smooth relaxes the creases skinning leaves at elbows and knees (rest shape as reference),
    Weighted Normal keeps hard surfaces (shoes, buttons) shading flat."""
    skinned = False
    for modifier in obj.modifiers:
        skinned = skinned or modifier.type == "ARMATURE"
    if not skinned:
        return
    smooth = obj.modifiers.new("corrective_smooth", "CORRECTIVE_SMOOTH")
    smooth.rest_source = "ORCO"
    smooth.smooth_type = "LENGTH_WEIGHTED"
    smooth.iterations = 5
    normals = obj.modifiers.new("weighted_normal", "WEIGHTED_NORMAL")
    normals.keep_sharp = True


def rigged_person(thing):
    """MakeHuman person built by `scene3d_people.py` (thing["rig_file"])."""
    with bpy.data.libraries.load(thing["rig_file"]) as (source, target):
        target.collections = ["person"]
    collection = target.collections[0]
    bpy.context.scene.collection.children.link(collection)
    collection.name = thing["id"] + "_person"
    rig = None
    for obj in collection.objects:
        obj.name = thing["id"] + "_" + obj.name
        if obj.type == "ARMATURE":
            rig = obj
        if obj.type == "MESH":
            smooth_deformation(obj)
    root = empty(thing["id"])
    rig.parent = root
    joints = {}
    bases = {}
    for joint in ("shoulder_l", "shoulder_r", "elbow_l", "elbow_r", "hip_l", "hip_r", "knee_l",
                  "knee_r", "neck"):
        bone = rig.pose.bones[PERSON_BONES[joint]]
        parent = bases.get(bone.parent.name) if bone.parent else None
        base = hanging(bone, parent or Euler((0, 0, 0)).to_quaternion())
        bases[bone.name] = base
        joints[joint] = PersonJoint(bone, base)
    head_bone = rig.data.bones["head"]
    head = empty(thing["id"] + "_head", None, (0, 0, 0))
    head.parent = rig
    head.parent_type = "BONE"
    head.parent_bone = "head"
    head.location = (0, -head_bone.length * 0.4, 0)  # from the bone's tail, back to the face
    RIGS[thing["id"]] = {"root": root, "joints": joints, "head": head,
                         "hands": {"right": (rig, "hand_r", "middle_01_r"),
                                   "left": (rig, "hand_l", "middle_01_l")}}  # grip: knuckle
    return root


def gold_visor(body):
    """The visor is the brownish material of NASA's model: make it a gold mirror."""
    for slot in body.material_slots:
        material = slot.material
        if material is None or not material.use_nodes:
            continue
        shader = material.node_tree.nodes.get("Principled BSDF")
        if shader is None:
            continue
        red, green, blue, _ = shader.inputs["Base Color"].default_value
        if red > blue * 1.4 and red > 0.2:
            shader.inputs["Base Color"].default_value = VISOR_GOLD
            shader.inputs["Metallic"].default_value = 1.0
            shader.inputs["Roughness"].default_value = 0.08


SUIT_WHITE = 0.6  # every channel above this: the suit's white fabric (not visor, PLSS details)


def set_input(shader, name, value):
    if name in shader.inputs:
        shader.inputs[name].default_value = value


def suit_fabric(body):
    """Look-dev of the white suit (references: ~17 nodes a material, normal detail on every
    surface): matte layered fabric with a sheen, a fine weave and soft folds as bump, and a slight
    tone variation, instead of a flat white plastic."""
    done = set()
    for slot in body.material_slots:
        material = slot.material
        if material is None or not material.use_nodes or material.name in done:
            continue
        shader = material.node_tree.nodes.get("Principled BSDF")
        if shader is None:
            continue
        color = shader.inputs["Base Color"].default_value
        if min(color[0], color[1], color[2]) < SUIT_WHITE:
            continue
        done.add(material.name)
        fabric_nodes(material, shader)


def fabric_nodes(material, shader):
    """Matte fabric with a sheen and a slight tone variation (large-scale noise). No bump: on the
    scan's scale a fine weave read as crumpled foil."""
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    coords = nodes.new("ShaderNodeTexCoord")
    folds = nodes.new("ShaderNodeTexNoise")
    folds.inputs["Scale"].default_value = 3.0
    folds.inputs["Detail"].default_value = 3.0
    tone = nodes.new("ShaderNodeValToRGB")
    tone.color_ramp.elements[0].color = (0.80, 0.80, 0.78, 1)
    tone.color_ramp.elements[1].color = (0.92, 0.92, 0.90, 1)
    links.new(coords.outputs["Generated"], folds.inputs["Vector"])
    links.new(folds.outputs["Fac"], tone.inputs["Fac"])
    links.new(tone.outputs["Color"], shader.inputs["Base Color"])
    set_input(shader, "Roughness", 0.8)
    set_input(shader, "Metallic", 0.0)
    set_input(shader, "Sheen Weight", 0.3)
    set_input(shader, "Sheen Roughness", 0.5)
    set_input(shader, "Specular IOR Level", 0.3)


def chest_front(body):
    """Point on the front of the chest (root space), where a tear opens."""
    front = 0.0
    for vertex in body.data.vertices:
        if 0.38 < vertex.co.z < 0.5 and abs(vertex.co.x) < 0.12:
            front = min(front, vertex.co.y)
    return (0.08, front - 0.01, 0.44)


def add_astronaut(thing):
    if thing.get("rig_file"):
        return rigged_astronaut(thing)
    root = empty(thing["id"])
    materials = {"suit": make_material(thing["id"] + "_suit", thing["material"])}
    for name in ("visor", "detail"):
        materials[name] = finish(thing["id"], name)
    joints = {}
    for name, parent_name, location in JOINT_TREE:
        parent = joints[parent_name] if parent_name else root
        joints[name] = empty(thing["id"] + "_" + name, parent, location)
    for name, kind, joint, location, scale, look, rounded in BODY:
        parent = joints[joint] if joint else root
        part(thing["id"] + "_" + name, kind, parent, location, scale, materials[look], rounded)
    RIGS[thing["id"]] = {"root": root, "joints": joints,
                         "hands": {"right": (joints["elbow_l"], None, 0.0),
                                   "left": (joints["elbow_r"], None, 0.0)}}
    return root


def surface_material(name, deep, land, detail_scale, roughness):
    """Procedural planet surface: noise picks between two colors (ocean/land, mare/highland)."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = roughness
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = detail_scale
    noise.inputs["Detail"].default_value = 8
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.48
    ramp.color_ramp.elements[0].color = (*deep, 1)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (*land, 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    return material


def photo_material(name, photo):
    """Real planet maps (NASA Blue Marble / CGI Moon Kit, public domain) on the sphere's UVs; the
    height map, when there is one, becomes bump."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.85
    color = nodes.new("ShaderNodeTexImage")
    color.image = bpy.data.images.load(photo["color"], check_existing=True)
    links.new(color.outputs["Color"], shader.inputs["Base Color"])
    if photo.get("height"):
        height = nodes.new("ShaderNodeTexImage")
        height.image = bpy.data.images.load(photo["height"], check_existing=True)
        height.image.colorspace_settings.name = "Non-Color"
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.4
        links.new(height.outputs["Color"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return material


def cloud_material(name, clouds):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (1, 1, 1, 1)
    image = nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(clouds, check_existing=True)
    links.new(image.outputs["Color"], shader.inputs["Alpha"])
    if hasattr(material, "surface_render_method"):
        material.surface_render_method = "BLENDED"
    return material


def add_planet(thing, deep, land, detail_scale, atmosphere):
    root = empty(thing["id"])
    photo = thing.get("photo") or {}
    if photo.get("color"):
        surface = photo_material(thing["id"] + "_surface", photo)
    else:
        surface = surface_material(thing["id"] + "_surface", deep, land, detail_scale, 0.7)
    part(thing["id"] + "_body", "sphere", root, (0, 0, 0), (1, 1, 1), surface)
    if photo.get("clouds"):
        sky = part(thing["id"] + "_clouds", "sphere", root, (0, 0, 0), (1.01, 1.01, 1.01),
                   cloud_material(thing["id"] + "_clouds", photo["clouds"]))
        sky.visible_shadow = False
    if atmosphere:
        glow = make_material(thing["id"] + "_air", {"color": [0.35, 0.6, 1.0], "metallic": 0,
                                                     "roughness": 1, "emission": 1.5,
                                                     "alpha": 0.12})
        if hasattr(glow, "surface_render_method"):
            glow.surface_render_method = "BLENDED"
        air = part(thing["id"] + "_air", "sphere", root, (0, 0, 0), (1.04, 1.04, 1.04), glow)
        air.visible_shadow = False
    return root


BODY_COLORS = {  # fallback colors when a body's map is not installed (dark, light)
    "moon": ((0.32, 0.32, 0.33), (0.62, 0.62, 0.6)),
    "mercury": ((0.3, 0.28, 0.26), (0.55, 0.52, 0.5)),
    "venus": ((0.7, 0.55, 0.3), (0.9, 0.8, 0.55)),
    "mars": ((0.4, 0.15, 0.06), (0.75, 0.4, 0.2)),
    "jupiter": ((0.55, 0.4, 0.28), (0.9, 0.82, 0.7)),
    "saturn": ((0.7, 0.6, 0.4), (0.92, 0.85, 0.65)),
    "uranus": ((0.45, 0.75, 0.8), (0.6, 0.85, 0.88)),
    "neptune": ((0.15, 0.3, 0.75), (0.3, 0.5, 0.9)),
}
AIRS = ("venus", "mars", "uranus", "neptune")  # bodies with a visible atmosphere rim
RING_RADII = (1.24, 2.27)  # Saturn's rings (C ring inner edge to A ring outer edge), in radii
SUN_GLOW = 30.0


def add_sun(thing):
    """The Sun glows: its photo (or a warm color) as emission, lighting nothing by itself."""
    root = empty(thing["id"])
    photo = (thing.get("photo") or {}).get("color")
    material = bpy.data.materials.new(thing["id"] + "_glow")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    glow = nodes.new("ShaderNodeEmission")
    glow.inputs["Strength"].default_value = SUN_GLOW
    glow.inputs["Color"].default_value = (1.0, 0.62, 0.25, 1)
    if photo:
        image = nodes.new("ShaderNodeTexImage")
        image.image = bpy.data.images.load(photo, check_existing=True)
        links.new(image.outputs["Color"], glow.inputs["Color"])
    links.new(glow.outputs["Emission"], output.inputs["Surface"])
    body = part(thing["id"] + "_body", "sphere", root, (0, 0, 0), (1, 1, 1), material)
    body.visible_shadow = False
    return root


def ring_material(name, photo):
    """Saturn's ring photo is a radial strip (inner edge → outer edge, color + alpha)."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.9
    if hasattr(material, "surface_render_method"):
        material.surface_render_method = "BLENDED"
    if not photo:
        shader.inputs["Base Color"].default_value = (0.8, 0.72, 0.55, 1)
        shader.inputs["Alpha"].default_value = 0.6
        return material
    coordinates = nodes.new("ShaderNodeTexCoord")
    radial = nodes.new("ShaderNodeVectorMath")
    radial.operation = "LENGTH"
    links.new(coordinates.outputs["Object"], radial.inputs[0])
    span = nodes.new("ShaderNodeMapRange")
    span.inputs["From Min"].default_value = RING_RADII[0]
    span.inputs["From Max"].default_value = RING_RADII[1]
    links.new(radial.outputs["Value"], span.inputs["Value"])
    strip = nodes.new("ShaderNodeCombineXYZ")
    strip.inputs["Y"].default_value = 0.5
    links.new(span.outputs["Result"], strip.inputs["X"])
    image = nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(photo, check_existing=True)
    image.extension = "EXTEND"
    links.new(strip.outputs["Vector"], image.inputs["Vector"])
    links.new(image.outputs["Color"], shader.inputs["Base Color"])
    links.new(image.outputs["Alpha"], shader.inputs["Alpha"])
    return material


def add_ring(thing, root):
    """Flat ring disc around the body, tilted with it (child of the root)."""
    photo = (thing.get("photo") or {}).get("ring")
    bpy.ops.mesh.primitive_circle_add(vertices=256, radius=RING_RADII[1], fill_type="NOTHING")
    outer = bpy.context.active_object
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.extrude_region_move()
    bpy.ops.transform.resize(value=(RING_RADII[0] / RING_RADII[1],) * 3)
    bpy.ops.object.mode_set(mode="OBJECT")
    outer.name = thing["id"] + "_ring"
    outer.data.materials.append(ring_material(thing["id"] + "_ring", photo))
    outer.parent = root
    outer.rotation_euler = (math.radians(27), 0, 0)  # Saturn's axial tilt
    return outer


def add_station(thing):
    root = empty(thing["id"])
    hull = make_material(thing["id"] + "_hull", thing["material"])
    panel = finish(thing["id"], "panel")
    metal = finish(thing["id"], "metal")
    sideways = (math.radians(90), 0, 0)
    core = part(thing["id"] + "_core", "cylinder", root, (0, 0, 0), (0.45, 0.45, 1.4), hull)
    core.rotation_euler = sideways
    node = part(thing["id"] + "_node", "sphere", root, (0, -1.45, 0), (0.55, 0.55, 0.55), hull)
    node.rotation_euler = sideways
    lab = part(thing["id"] + "_lab", "cylinder", root, (0, -1.45, 0.9), (0.35, 0.35, 0.6), hull)
    lab.rotation_euler = (0, 0, 0)
    part(thing["id"] + "_truss", "cube", root, (0, 0.4, 0), (3.2, 0.08, 0.08), metal)
    for side in (-1, 1):
        for row in (-1, 1):
            name = thing["id"] + f"_panel_{side}_{row}"
            location = (side * 2.3, 0.4, row * 0.55)
            wing = part(name, "plane", root, location, (0.8, 0.45, 1), panel)
            wing.rotation_euler = sideways
    return root


def add_prefab(thing):
    """The prefab root for `thing`, or None when the kind is not a prefab."""
    kind = thing["kind"]
    if kind == "person":  # without MPFB: the primitive figure, still animated
        return rigged_person(thing) if thing.get("rig_file") else add_astronaut(thing)
    if kind == "astronaut":
        return add_astronaut(thing)
    if kind == "earth":
        return add_planet(thing, (0.02, 0.1, 0.35), (0.12, 0.38, 0.12), 14.0, True)
    if kind == "sun":
        return add_sun(thing)
    if kind in ("room", "phone", "car_key", "card", "cash", "document"):
        import scene3d_interiors  # imports this module's helpers (circular at top level)
        return scene3d_interiors.add_interior(thing)
    if kind in ("house", "stock_screen"):
        import scene3d_finance  # imports this module's helpers (circular at top level)
        return scene3d_finance.add_finance(thing)
    if kind in ("icon", "map"):
        import scene3d_graphics  # imports this module's helpers (circular at top level)
        return scene3d_graphics.add_graphic(thing)
    if kind in ("wafer", "die", "chip", "transistor"):
        import scene3d_electronics  # imports this module's helpers (circular at top level)
        return scene3d_electronics.add_electronic(thing)
    if kind in BODY_COLORS:
        deep, land = BODY_COLORS[kind]
        root = add_planet(thing, deep, land, 6.0, kind in AIRS)
        if kind == "saturn":
            add_ring(thing, root)
        return root
    if kind == "station":
        return add_station(thing)
    return None
