"""Named actions turned into keyframes inside Blender (imported by `scene3d_runner.py`).

The LLM directs with verbs (Kubrick, Anim-Director: the planner speaks in shots and actions, a
fixed program does the keyframing). The math lives in `scene3d_motion` (testable without Blender).
Body actions (struggle, go_limp, leak, tear) need an astronaut; camera actions (push_in, pull_out,
orbit) move the camera of the shot that is on screen at the action's start.
"""
import math

import bpy
import scene3d_motion as motion
from mathutils import Vector
from scene3d_prefabs import RIGS, empty, make_material, part

FPS = 30
BODY_ACTIONS = ("walk", "struggle", "go_limp", "leak", "tear", "look_at")
LOOK_TURN = 1.2  # seconds a character takes to turn toward what it looks at
LOOK_TILT = 40.0  # degrees the head tilts at most
CAMERA_ACTIONS = ("push_in", "pull_out", "orbit")
TEAR_AT = (0.2, -0.225, 0.05)  # on the chest, below-right of the chest box (astronaut space)
LEAK_LOOK = {"color": [0.85, 0.93, 1.0], "metallic": 0, "roughness": 0.5, "emission": 4.0,
             "alpha": 1.0}
TEAR_LOOK = {"color": [0.03, 0.03, 0.035], "metallic": 0, "roughness": 0.9, "emission": 0.0,
             "alpha": 1.0}


def frame(time):
    return 1 + round(time * FPS)


def key_rotation(obj, degrees, time):
    obj.rotation_euler = (math.radians(degrees[0]), math.radians(degrees[1]),
                          math.radians(degrees[2]))
    obj.keyframe_insert("rotation_euler", frame=frame(time))


def key_location(obj, location, time):
    obj.location = location
    obj.keyframe_insert("location", frame=frame(time))


def key_scale(obj, scale, time):
    obj.scale = scale
    obj.keyframe_insert("scale", frame=frame(time))


def current_degrees(obj):
    angles = obj.rotation_euler
    return (math.degrees(angles[0]), math.degrees(angles[1]), math.degrees(angles[2]))


def add(first, second):
    return (first[0] + second[0], first[1] + second[1], first[2] + second[2])


def key_poses(rig, poses):
    for time, values in poses:
        for joint, angles in values.items():
            key_rotation(rig["joints"][joint], angles, time)


def location_at(obj, time):
    """World position of `obj` at `time`, after the keys already written."""
    bpy.context.scene.frame_set(frame(time))
    return obj.matrix_world.translation.copy()


def leak(root, action, look):
    breach = Vector(action.get("at") or RIGS.get(root.name, {}).get("tear_at") or TEAR_AT)
    plan = motion.leak_particles(action["start"], action["end"], action["strength"],
                                 action.get("direction") or (0, -1, 0))
    for index, particle in enumerate(plan):
        source = location_at(root, particle["t0"]) + root.matrix_world.to_3x3() @ breach
        size = (particle["size"],) * 3
        drop = part(root.name + f"_leak_{index}", "sphere", None, source, size, look)
        drop.visible_shadow = False
        key_scale(drop, (0, 0, 0), 0)
        key_scale(drop, (0, 0, 0), max(0, particle["t0"] - 1 / FPS))
        key_scale(drop, size, particle["t0"])
        key_location(drop, source, particle["t0"])
        end = source + Vector(particle["offset"])
        key_location(drop, end, particle["t1"])
        key_scale(drop, (particle["size"] * 0.3,) * 3, particle["t1"])
        key_scale(drop, (0, 0, 0), particle["t1"] + 1 / FPS)


def tear(root, action, look):
    holder = empty(root.name + "_tear", root,
                   action.get("at") or RIGS.get(root.name, {}).get("tear_at") or TEAR_AT)
    patch = part(root.name + "_tear_patch", "sphere", holder, (0, 0, 0), (1, 1, 1), look)
    full = (0.09 * action["strength"], 0.02, 0.06 * action["strength"])
    key_scale(patch, (0, 0, 0), 0)
    key_scale(patch, (0, 0, 0), action["start"])
    key_scale(patch, full, min(action["end"], action["start"] + 0.3))


def walk(obj, rig, action, gravity):
    """Walk cycle on the joints and the root moved forward (the way the body faces, -y) with the
    gait's bounce; speed from the gravity (Froude similarity)."""
    poses, path = motion.walk_poses(action["start"], action["end"], action["strength"], gravity)
    key_poses(rig, poses)
    origin = location_at(obj, action["start"])
    forward = obj.matrix_world.to_3x3() @ Vector((0, -1, 0))
    forward.z = 0
    if forward.length < 0.01:
        forward = Vector((0, -1, 0))
    forward.normalize()
    for time, distance, lift in path:
        key_location(obj, origin + forward * distance + Vector((0, 0, lift)), time)


def signed_turn(facing, toward):
    """Degrees (counterclockwise from above) that turn `facing` onto `toward` (both flat)."""
    cross = facing.x * toward.y - facing.y * toward.x
    dot = facing.x * toward.x + facing.y * toward.y
    return math.degrees(math.atan2(cross, dot))


def look_at(obj, rig, action, objects):
    """The body turns toward the object (root yaw) and the head tilts to it (neck), then holds."""
    target = objects.get(action.get("to", ""))
    if target is None:
        return
    start = action["start"]
    end = action["end"]
    there = location_at(target, start)
    here = obj.matrix_world.translation.copy()
    flat = there - here
    flat.z = 0
    if flat.length < 0.01:
        return
    facing = obj.matrix_world.to_3x3() @ Vector((0, -1, 0))
    facing.z = 0
    if facing.length < 0.01:
        facing = Vector((0, -1, 0))
    settle = start + min(LOOK_TURN, max(0.3, (end - start) / 2))
    before = current_degrees(obj)
    key_rotation(obj, before, start)
    key_rotation(obj, add(before, (0, 0, signed_turn(facing, flat))), settle)
    eye = rig["head"].matrix_world.translation
    rise = math.degrees(math.atan2(there.z - eye.z, flat.length))
    tilt = max(-LOOK_TILT, min(LOOK_TILT, rise)) * min(1.0, action.get("strength", 1.0))
    neck = rig["joints"]["neck"]
    rest = current_degrees(neck)
    raised = (rest[0] - tilt, rest[1], rest[2])  # negative x lifts the head (+x drops it)
    key_rotation(neck, rest, start)
    key_rotation(neck, raised, settle)
    key_rotation(neck, raised, end)


def body_action(obj, action, looks, gravity="earth", objects=None):
    rig = RIGS.get(obj.name)
    kind = action["kind"]
    if rig is None:
        return
    if kind == "walk":
        walk(obj, rig, action, gravity)
    elif kind == "struggle":
        key_poses(rig, motion.struggle_poses(action["start"], action["end"], action["strength"]))
    elif kind == "go_limp":
        key_poses(rig, motion.limp_poses(action["start"], action["end"], action["strength"]))
    elif kind == "leak":
        leak(obj, action, looks["leak"])
    elif kind == "tear":
        tear(obj, action, looks["tear"])
    elif kind == "look_at":
        look_at(obj, rig, action, objects or {})


def object_action(obj, action):
    kind = action["kind"]
    start = action["start"]
    end = action["end"]
    strength = action["strength"]
    if kind == "float":
        base = current_degrees(obj)
        for time, offset in motion.sway(start, end, strength):
            key_rotation(obj, add(base, offset), time)
    elif kind == "spin":
        base = current_degrees(obj)
        key_rotation(obj, base, start)
        key_rotation(obj, add(base, motion.tumble(strength)), end)
    elif kind == "drift":
        origin = tuple(location_at(obj, start))
        key_location(obj, origin, start)
        direction = action.get("direction") or (0, 0, 1)
        key_location(obj, motion.drift_end(origin, direction, strength, end - start), end)
    elif kind in ("fade_in", "fade_out"):
        full = tuple(obj.scale)
        first, last = ((0, 0, 0), full) if kind == "fade_in" else (full, (0, 0, 0))
        if kind == "fade_in":
            key_scale(obj, first, 0)
        key_scale(obj, first, start)
        key_scale(obj, last, end)
    elif kind == "pulse" and obj.active_material:
        socket = obj.active_material.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
        for time, value in motion.pulses(start, end, strength):
            socket.default_value = value
            socket.keyframe_insert("default_value", frame=frame(time))


def camera_move(camera, target, move, start, end):
    """Camera move of a whole shot (static shots get no keys)."""
    if move != "static":
        camera_action(camera, target, {"kind": move, "start": start, "end": end, "strength": 1.0})


def camera_action(camera, target, action):
    start = action["start"]
    end = action["end"]
    strength = action["strength"]
    eye = tuple(location_at(camera, start))
    aim = tuple(location_at(target, start))
    key_location(camera, eye, start)
    if action["kind"] == "orbit":
        for time, point in motion.orbit_points(eye, aim, 30 * strength, start, end):
            key_location(camera, point, time)
        return
    share = 0.35 * strength if action["kind"] == "push_in" else -0.35 * strength
    point = motion.toward(eye, aim, share)
    if eye[2] < aim[2]:  # from a low angle, pulling out would sink the camera into the ground
        point = (point[0], point[1], max(point[2], eye[2]))
    key_location(camera, point, end)


def camera_at(cameras, time):
    """(camera, target) of the shot on screen at `time`; `cameras` is [(start, camera, target)]."""
    current = cameras[0]
    for item in cameras:
        if item[0] <= time:
            current = item
    return current[1], current[2]


def apply_actions(actions, objects, cameras, gravity="earth"):
    looks = {"leak": make_material("leak", LEAK_LOOK), "tear": make_material("tear", TEAR_LOOK)}
    ordered = sorted(actions, key=lambda item: item["start"])
    for action in ordered:
        if action["kind"] in CAMERA_ACTIONS:
            camera, target = camera_at(cameras, action["start"])
            camera_action(camera, target, action)
        elif action["target"] in objects:
            obj = objects[action["target"]]
            if action["kind"] in BODY_ACTIONS:
                body_action(obj, action, looks, gravity, objects)
            else:
                object_action(obj, action)
