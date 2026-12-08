"""Runs inside Blender once: NASA's Astronaut.glb (EMU suit, public domain, no skeleton) → rigged
`astronaut_rig.blend` with the same joints as the primitive astronaut, so every action works on it.

`blender -b --factory-startup -P scene3d_rig.py -- Astronaut.glb astronaut_rig.blend`

Steps: stand the mesh up (Z up, facing -Y, HEIGHT tall, pelvis at the origin), measure the
landmarks from the vertices (arm line, legs), build bones named like the joints, bind with
automatic (heat) weights, lower the arms from the T-pose and keep that as the rest pose. Bone rolls
are set so a bone's X axis is the world X axis: limbs bend about X like the primitive's joints.
"""
import math
import sys

import bpy
from mathutils import Matrix, Vector

HEIGHT = 1.9
HIP = 0.5  # pelvis height as a share of the height (EMU suits sit the hips a bit low)
NECK = 0.84
KNEE = 0.27
ANKLE = 0.05
BACKPACK = 0.36  # meters behind the chest front where the backpack (rigid) starts
FALLOFF = 4  # inverse-distance power of the skin weights (higher = stiffer limbs)
ARMS_DOWN = 72  # degrees the arms are lowered from the T-pose for the rest pose
LIMBS = (("shoulder_l", "elbow_l"), ("shoulder_r", "elbow_r"), ("hip_l", "knee_l"),
         ("hip_r", "knee_r"))


def arguments():
    args = sys.argv[sys.argv.index("--") + 1:]
    return args[0], args[1]


def import_mesh(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = []
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            meshes.append(obj)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    body = bpy.context.view_layer.objects.active
    body.parent = None
    body.matrix_world = body.matrix_world.copy()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for obj in list(bpy.data.objects):
        if obj is not body:
            bpy.data.objects.remove(obj)
    body.name = "astronaut_body"
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
    return body


def points(body):
    return [body.matrix_world @ vertex.co for vertex in body.data.vertices]


def extent(found):
    low = Vector((min(p.x for p in found), min(p.y for p in found), min(p.z for p in found)))
    high = Vector((max(p.x for p in found), max(p.y for p in found), max(p.z for p in found)))
    return low, high


def stand_up(body):
    """Z up (the thinnest side is front-back; of the other two, the one that is not the arm span
    is the height), feet on z=0, centered, HEIGHT tall, visor toward -Y."""
    low, high = extent(points(body))
    size = high - low
    if size.y > size.z:  # lying on its back (Y up from glTF): stand it up
        body.data.transform(Matrix.Rotation(math.radians(90), 4, "X"))
    low, high = extent(points(body))
    if high.x - low.x < high.y - low.y:  # arm span along Y: turn it to X
        body.data.transform(Matrix.Rotation(math.radians(90), 4, "Z"))
    low, high = extent(points(body))
    factor = HEIGHT / (high.z - low.z)
    body.data.transform(Matrix.Scale(factor, 4))
    low, high = extent(points(body))
    center = (low + high) / 2
    body.data.transform(Matrix.Translation((-center.x, -center.y, -low.z)))
    if visor_side(body) < 0:  # the face looks to +Y (backpack on -Y): turn it around
        body.data.transform(Matrix.Rotation(math.pi, 4, "Z"))


def visor_side(body):
    """Mean Y of the head's front-most vertices relative to the body: <0 means facing -Y."""
    head = []
    for point in points(body):
        if point.z > 0.86 * HEIGHT:
            head.append(point)
    low, high = extent(head)
    middle = (low.y + high.y) / 2
    pack = 0.0
    count = 0
    for point in points(body):
        if 0.55 * HEIGHT < point.z < 0.8 * HEIGHT and abs(point.x) < 0.1 * HEIGHT:
            pack += point.y - middle
            count += 1
    return -pack / max(count, 1)  # the backpack is behind: its side is the back


def mean_x(found, side):
    total = 0.0
    count = 0
    for point in found:
        if (point.x < 0) == (side == "l"):
            total += point.x
            count += 1
    return total / max(count, 1)


def landmarks(body):
    """Joint positions measured from the mesh (feet on z=0)."""
    every = points(body)
    low, high = extent(every)
    span = high.x
    arm = []
    for point in every:
        if abs(point.x) > 0.6 * span:
            arm.append(point)
    arm_z = sum(point.z for point in arm) / max(len(arm), 1)
    knees = []
    ankles = []
    for point in every:
        if abs(point.z - KNEE * HEIGHT) < 0.03 * HEIGHT:
            knees.append(point)
        if abs(point.z - ANKLE * HEIGHT) < 0.03 * HEIGHT:
            ankles.append(point)
    marks = {"pelvis": Vector((0, 0, HIP * HEIGHT)), "neck": Vector((0, 0, NECK * HEIGHT)),
             "head_top": Vector((0, 0, HEIGHT))}
    shoulder_x = 0.19 * HEIGHT
    wrist_x = span - 0.07 * HEIGHT
    for side, sign in (("l", -1), ("r", 1)):
        marks["shoulder_" + side] = Vector((sign * shoulder_x, 0, arm_z))
        marks["elbow_" + side] = Vector((sign * (shoulder_x + wrist_x) / 2, 0, arm_z))
        marks["wrist_" + side] = Vector((sign * wrist_x, 0, arm_z))
        knee_x = mean_x(knees, side)
        marks["hip_" + side] = Vector((knee_x, 0, HIP * HEIGHT - 0.03 * HEIGHT))
        marks["knee_" + side] = Vector((knee_x, 0, KNEE * HEIGHT))
        marks["ankle_" + side] = Vector((mean_x(ankles, side), 0, ANKLE * HEIGHT))
    return marks


def add_bone(bones, name, head, tail, parent, up):
    bone = bones.new(name)
    bone.head = head
    bone.tail = tail
    bone.parent = parent
    bone.align_roll(up)
    return bone


def build_armature(marks):
    data = bpy.data.armatures.new("astronaut_rig")
    rig = bpy.data.objects.new("astronaut_rig", data)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = data.edit_bones
    forward = Vector((0, -1, 0))
    back = Vector((0, 1, 0))
    pelvis = add_bone(bones, "pelvis", marks["pelvis"], marks["neck"] - Vector((0, 0, 0.25)),
                      None, back)
    add_bone(bones, "neck", marks["neck"], marks["head_top"], pelvis, forward)  # up: Z to -Y
    for side in ("l", "r"):
        shoulder = add_bone(bones, "shoulder_" + side, marks["shoulder_" + side],
                            marks["elbow_" + side], pelvis, forward)
        add_bone(bones, "elbow_" + side, marks["elbow_" + side], marks["wrist_" + side],
                 shoulder, forward)
        hip = add_bone(bones, "hip_" + side, marks["hip_" + side], marks["knee_" + side],
                       pelvis, back)
        add_bone(bones, "knee_" + side, marks["knee_" + side], marks["ankle_" + side], hip, back)
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def segment_distance(point, head, tail):
    along = tail - head
    share = max(0.0, min(1.0, (point - head).dot(along) / max(along.length_squared, 1e-9)))
    return (point - (head + along * share)).length


def chest_front(body):
    front = 0.0
    for point in points(body):
        if 0.7 * HEIGHT < point.z < 0.78 * HEIGHT and abs(point.x) < 0.06 * HEIGHT:
            front = min(front, point.y)
    return front


def rigid_bone(co, marks, front):
    """Parts that must not bend: helmet → neck; backpack (PLSS) and the hard upper torso
    (chest panel) → pelvis. Limbs keep the smooth distance weights."""
    if co.z > marks["neck"].z + 0.02 and abs(co.x) < 0.16 * HEIGHT:
        return "neck"
    torso = marks["hip_l"].z + 0.05 < co.z < marks["neck"].z + 0.02
    if torso and co.y > front + BACKPACK:
        return "pelvis"
    if torso and abs(co.x) < abs(marks["shoulder_l"].x) * 0.7:
        return "pelvis"
    return None


def gild_visor(body, marks):
    """Faces on the front of the helmet get a gold mirror (the EMU's sun visor)."""
    gold = bpy.data.materials.new("visor_gold")
    gold.use_nodes = True
    shader = gold.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (1.0, 0.71, 0.29, 1)
    shader.inputs["Metallic"].default_value = 1.0
    shader.inputs["Roughness"].default_value = 0.06
    body.data.materials.append(gold)
    slot = len(body.data.materials) - 1
    top = marks["neck"].z + 0.04 * HEIGHT
    for face in body.data.polygons:
        center = face.center
        if center.z > top and face.normal.y < -0.35 and abs(center.x) < 0.09 * HEIGHT:
            face.material_index = slot


def bind(body, rig):
    """Skinning by distance to the bones: the two nearest bones share each vertex, weighted by
    inverse distance (FALLOFF power). Heat weights fail on NASA's multi-part, non-manifold mesh."""
    bones = []
    for bone in rig.data.bones:
        bones.append((bone.name, bone.head_local.copy(), bone.tail_local.copy()))
    groups = {}
    for name, _, _ in bones:
        groups[name] = body.vertex_groups.new(name=name)
    marks = landmarks(body)
    front = chest_front(body)
    for vertex in body.data.vertices:
        rigid = rigid_bone(vertex.co, marks, front)
        if rigid:
            groups[rigid].add([vertex.index], 1.0, "REPLACE")
            continue
        ranked = []
        for name, head, tail in bones:
            ranked.append((segment_distance(vertex.co, head, tail), name))
        ranked.sort()
        nearest = ranked[:2]
        weights = []
        for distance, name in nearest:
            weights.append((1.0 / max(distance, 1e-4) ** FALLOFF, name))
        total = sum(weight for weight, _ in weights)
        for weight, name in weights:
            groups[name].add([vertex.index], weight / total, "REPLACE")
    body.parent = rig
    modifier = body.modifiers.new("rig", "ARMATURE")
    modifier.object = rig


def lower_arms(body, rig):
    """T-pose → arms down, kept as the rest pose (mesh baked, bones re-rolled)."""
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="POSE")
    for side, sign in (("l", -1), ("r", 1)):  # about +Y: negative lowers the left (-x) arm
        bone = rig.pose.bones["shoulder_" + side]
        bone.rotation_mode = "XYZ"
        world = Matrix.Rotation(math.radians(sign * ARMS_DOWN), 4, "Y")
        bone.matrix = Matrix.Translation(bone.head) @ world @ Matrix.Translation(-bone.head) \
            @ bone.matrix
    bpy.context.view_layer.update()
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.objects.active = body
    modifier = body.modifiers[0]
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode="EDIT")
    for limb in LIMBS:
        for name in limb:  # bone pointing down: Z to +Y makes the bone's X the world X
            rig.data.edit_bones[name].align_roll(Vector((0, 1, 0)))
    bpy.ops.object.mode_set(mode="OBJECT")
    again = body.modifiers.new("rig", "ARMATURE")
    again.object = rig


def center_on_pelvis(body, rig, marks):
    """Pelvis at the origin, like the primitive astronaut's root."""
    shift = Matrix.Translation(-marks["pelvis"])
    body.data.transform(shift)
    rig.data.transform(shift)


def main():
    source, output = arguments()
    body = import_mesh(source)
    stand_up(body)
    marks = landmarks(body)
    gild_visor(body, marks)
    rig = build_armature(marks)
    bind(body, rig)
    lower_arms(body, rig)
    center_on_pelvis(body, rig, marks)
    for bone in rig.pose.bones:
        bone.rotation_mode = "XYZ"
    bpy.ops.wm.save_as_mainfile(filepath=output)
    print("RIG", len(body.data.vertices), [group.name for group in body.vertex_groups])


main()
