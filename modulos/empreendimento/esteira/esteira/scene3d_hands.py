"""Hands (runs inside Blender): holding an object with the fingers closed around it and handing
it to another character.

- Grip point: an empty in the palm of each hand (bone-parented to the middle finger's base for a
  MakeHuman person, under the elbow joint for the astronauts); held objects follow it.
- Grip fitted to the shape (GraspIt!'s auto-grasp, Miller & Allen 2004; contact without
  penetration as in ContactOpt): each finger closes phalanx by phalanx, base first; a phalanx
  stops when the finger touches the object's real surface (BVH of its meshes) and the ones after
  it keep closing, so the fingers wrap the shape: a pinch on a card, an open hand on a thick box,
  a fist on a thin ring. Computed by forward kinematics in the hand's rest frame (the object
  rides on the hand, so the fit holds in every pose).
- Finger curl: every phalanx bends about the axis of the finger's own rest curvature (the cross
  product of its first and second segments), so fingers close toward the palm on either hand
  and on any body; small objects get a tighter grip than a sheet of paper.
- hand_over: both characters turn to face each other, reach out, the object switches hands at the
  middle of the action (two Child Of constraints with constant influence keys), the giver opens
  and lowers the hand, the receiver closes it and holds the object.
"""
import math

import bpy
import scene3d_motion as motion
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
from scene3d_prefabs import RIGS, empty

FINGERS = ("index", "middle", "ring", "pinky")
CURL = {"car_key": 80, "card": 70, "phone": 55, "cash": 60, "document": 35}  # degrees per joint
CURL_DEFAULT = 60
THUMB_SHARE = 0.5
SEGMENT_SHARE = (1.0, 1.1, 0.8)  # base, middle and tip phalanges
HOLD_POSE = {"shoulder": (-25, 0, 0), "elbow": (-80, 0, 0)}  # degrees: forearm raised in front
REACH_POSE = {"shoulder": (-60, 0, 0), "elbow": (-25, 0, 0)}  # arm held out to the other person
GLOVE = (0, 0, -0.4)  # primitive astronaut: the glove under the elbow joint
FINGER_RADIUS = 0.009  # meters: half a finger's thickness
GRASP_STEP = 3.0  # degrees per closing step
FINGER_LIMITS = (90, 100, 80)  # base, middle, tip phalanges
THUMB_LIMITS = (50, 45, 45)
SEAT_STEP = 0.002  # meters per step sliding the object into the palm
SEAT_LIMIT = 0.08
THIN = 0.005  # meters: thinner objects (cards, notes, paper) are pinched in the fingers
PALM_SKIN = 0.013  # meters from the hand bones to the palm's skin
PALM_CONTACT = 0.002
PALM_REST = 0.04  # meters of a held object's width that sit on the palm before the fingers
BASE_SHARE = 0.9  # how far along the base phalanx a wide object's far edge may reach
PALM_GRID = (0.25, 0.5, 0.75, 1.0)
TURN_SHARE = 0.3  # share of the hand-over spent turning to face each other
GRIPS = {}  # (character id, side) -> grip empty


def frame(seconds):
    return 1 + round(seconds * bpy.context.scene.render.fps)


def degrees(angles):
    return tuple(math.radians(value) for value in angles)


def motion_side(side):
    """Own right hand = the motion's "_l" joints (screen left on a character facing -y)."""
    return "l" if side == "right" else "r"


def grip_offset(rig, bone, grip):
    """Bone-parent offset (counted from the bone's tail) of the grip: a share of the bone back
    from its tail, or the head of another bone (a person's middle knuckle, fixed on the hand)."""
    hand = rig.data.bones[bone]
    if isinstance(grip, str):
        tail = hand.matrix_local @ Matrix.Translation((0, hand.length, 0))
        return tail.inverted() @ rig.data.bones[grip].head_local
    return (0, -hand.length * grip, 0)


def offset_to(rig, bone, point):
    """Bone-parent offset (from the bone's tail) of an armature rest point."""
    hand = rig.data.bones[bone]
    tail = hand.matrix_local @ Matrix.Translation((0, hand.length, 0))
    return tail.inverted() @ point


def grip_matrix(rig, bone, point):
    """Rest matrix (armature space) of a grip at `point`, oriented like the hand."""
    hand = rig.data.bones[bone]
    tail = hand.matrix_local @ Matrix.Translation((0, hand.length, 0))
    return tail @ Matrix.Translation(offset_to(rig, bone, point))


def bounds(held):
    """Bounding box (low, high corners) of the held object in its own frame."""
    bpy.context.view_layer.update()
    to_held = held.matrix_world.inverted()
    low = Vector((1e9, 1e9, 1e9))
    high = Vector((-1e9, -1e9, -1e9))
    for part_obj in [held, *held.children_recursive]:
        if part_obj.type != "MESH":
            continue
        for corner in part_obj.bound_box:
            point = to_held @ part_obj.matrix_world @ Vector(corner)
            for axis in range(3):
                low[axis] = min(low[axis], point[axis])
                high[axis] = max(high[axis], point[axis])
    return low, high


def power_frame(rig, bone, grip, normal, box):
    """Rest matrix (armature space) of the held object's origin in a power grasp: thinnest side
    flat on the palm, longest side across it (like a bar in a fist). The palm takes PALM_REST of
    its width; what is wider runs along the base phalanges, so the fingers wrap its far edge."""
    low, high = box
    wrist = rig.data.bones[bone].head_local
    knuckle = rig.data.bones[grip].head_local
    along = knuckle - wrist
    along -= normal * along.dot(normal)
    along.normalize()
    size = high - low
    thin, middle, longest = sorted(range(3), key=size.__getitem__)
    columns = [None, None, None]
    columns[thin] = -normal  # the object's front (a phone's screen) faces away from the palm
    columns[longest] = along.cross(normal)
    columns[middle] = along
    turn = Matrix(columns).transposed()
    if turn.determinant() < 0:
        columns[middle] = -along
        turn = Matrix(columns).transposed()
    base = rig.data.bones[grip].length * BASE_SHARE
    beyond = min(max(size[middle] - PALM_REST, 0.0), base)
    reach = knuckle + along * (beyond - size[middle] / 2)
    origin = reach - turn @ ((low + high) / 2)
    return Matrix.Translation(origin) @ turn.to_4x4()


def object_tree(held, grip):
    """BVH of the held object's meshes placed at the grip (hand rest frame)."""
    bpy.context.view_layer.update()
    to_held = held.matrix_world.inverted()
    points = []
    faces = []
    for part_obj in [held, *held.children_recursive]:
        if part_obj.type != "MESH":
            continue
        place = grip @ to_held @ part_obj.matrix_world
        offset = len(points)
        for vertex in part_obj.data.vertices:
            points.append(place @ vertex.co)
        for polygon in part_obj.data.polygons:
            face = []
            for index in polygon.vertices:
                face.append(offset + index)
            faces.append(face)
    if not faces:
        return None
    return BVHTree.FromPolygons(points, faces)


def touches(tree, point, radius=None):
    """A finger (or the palm skin, smaller radius) touches or enters the object at `point`."""
    found, normal, _, distance = tree.find_nearest(point)
    if found is None:
        return False
    inside = (point - found).dot(normal) < 0
    return inside or distance < (FINGER_RADIUS if radius is None else radius)


def chains(rig, side):
    """{finger: [pose bones base→tip]} of one hand."""
    suffix = "r" if side == "right" else "l"
    found = {}
    for finger in (*FINGERS, "thumb"):
        bones = []
        for index in range(3):
            bone = rig.pose.bones.get(f"{finger}_0{index + 1}_{suffix}")
            if bone:
                bones.append(bone)
        if bones:
            found[finger] = bones
    return found


def local_turn(bone, angle):
    rest = bone.bone.matrix_local.to_quaternion()
    turn = Quaternion(curl_axis(bone), math.radians(angle))
    return rest.inverted() @ turn @ rest


def finger_points(chain, angles):
    """Middle and tip of each phalanx (hand rest frame) for the given bend angles: forward
    kinematics M = M_parent · rest_parent⁻¹ · rest · R_local."""
    points = []
    parent_rest = chain[0].bone.parent.matrix_local
    parent_pose = parent_rest
    for bone, angle in zip(chain, angles, strict=True):
        rest = bone.bone.matrix_local
        pose = parent_pose @ parent_rest.inverted() @ rest @ local_turn(bone, angle).to_matrix(
        ).to_4x4()
        length = bone.bone.length
        points.append([pose @ Vector((0, length / 2, 0)), pose @ Vector((0, length, 0))])
        parent_rest = rest
        parent_pose = pose
    return points


def close_finger(chain, tree, limits):
    """GraspIt! auto-grasp of one finger: angles of its phalanges, closed until contact."""
    angles = [0.0] * len(chain)
    for index in range(len(chain)):
        while angles[index] < limits[index]:
            angles[index] += GRASP_STEP
            points = finger_points(chain, angles)
            hit = False
            for segment in points[index:]:
                for point in segment:
                    hit = hit or touches(tree, point)
            if hit:
                angles[index] -= GRASP_STEP
                break
    return angles


def palm_normal(hand_chains):
    """Direction (hand rest frame) from the knuckles into the palm: where curled fingers go,
    without the part along the fingers."""
    chain = hand_chains.get("middle") or next(iter(hand_chains.values()))
    straight = finger_points(chain, [0.0] * len(chain))
    curled = finger_points(chain, [60.0] * len(chain))
    along = (straight[-1][1] - chain[0].bone.head_local).normalized()
    toward = curled[-1][1] - straight[-1][1]
    toward -= along * toward.dot(along)
    return toward.normalized()


def palm_points(rig, bone, hand_chains, normal):
    """Palm skin (hand rest frame): a grid from the wrist to each finger's knuckle, PALM_SKIN
    in front of the bones on the palm side."""
    wrist = rig.data.bones[bone].head_local
    points = []
    for finger, chain in hand_chains.items():
        if finger == "thumb":
            continue
        for share in PALM_GRID:
            points.append(wrist.lerp(chain[0].bone.head_local, share) + normal * PALM_SKIN)
    return points


def blocked(hand_chains, tree, palm):
    """The open hand already touches the object: straight fingers or palm skin."""
    for point in palm:
        if touches(tree, point, PALM_CONTACT):
            return True
    for finger, chain in hand_chains.items():
        if finger == "thumb":
            continue
        for segment in finger_points(chain, [0.0] * len(chain)):
            for point in segment:
                if touches(tree, point):
                    return True
    return False


def seat(held, hand_chains, grip, palm, normal):
    """Slides the object out along the palm normal from inside the hand until the open hand
    clears it: it then rests on the palm skin. Returns (grip matrix, shift)."""
    offset = 0.0
    while offset < SEAT_LIMIT:
        placed = Matrix.Translation(normal * offset) @ grip
        tree = object_tree(held, placed)
        if tree is None or not blocked(hand_chains, tree, palm):
            return placed, normal * offset
        offset += SEAT_STEP
    return Matrix.Translation(normal * offset) @ grip, normal * offset


def fit_grip(character, side, held):
    """{pose bone: degrees} that wrap one hand around `held` (and seats the object in the
    palm); None when the hand has no fingers (astronaut gloves) or the object no mesh."""
    holder, bone, grip = RIGS[character]["hands"][side]
    if not bone or not chains(holder, side):
        return None
    hand_chains = chains(holder, side)
    box = bounds(held)
    normal = palm_normal(hand_chains)
    point = grip_point(character, side)
    point.rotation_mode = "QUATERNION"
    palm = []
    if min(box[1] - box[0]) >= THIN:  # a body to close the hand on; thin ones are pinched
        rest_grip = power_frame(holder, bone, grip, normal, box)
        palm = palm_points(holder, bone, hand_chains, normal)
        hand_turn = holder.data.bones[bone].matrix_local.to_3x3()
        point.rotation_quaternion = (hand_turn.inverted() @ rest_grip.to_3x3()).to_quaternion()
    else:
        rest_grip = grip_matrix(holder, bone, holder.data.bones[grip].head_local)
        point.rotation_quaternion = (1, 0, 0, 0)
    placed, shift = seat(held, hand_chains, rest_grip, palm, normal)
    point.location = offset_to(holder, bone, rest_grip.translation + shift)
    tree = object_tree(held, placed)
    if tree is None:
        return None
    angles = {}
    for finger, chain in chains(holder, side).items():
        limits = THUMB_LIMITS if finger == "thumb" else FINGER_LIMITS
        for pose_bone, angle in zip(chain, close_finger(chain, tree, limits), strict=True):
            angles[pose_bone] = angle
    return angles


def key_grip(angles, seconds):
    for pose_bone, angle in angles.items():
        pose_bone.rotation_mode = "QUATERNION"
        pose_bone.rotation_quaternion = local_turn(pose_bone, angle)
        pose_bone.keyframe_insert("rotation_quaternion", frame=frame(seconds))


def grasp(character, side, held, kind, seconds):
    """Closes a hand on `held`: fitted to its shape, or a fixed curl when it cannot be fitted."""
    angles = fit_grip(character, side, held)
    if angles:
        key_grip(angles, seconds)
    else:
        curl(character, side, CURL.get(kind, CURL_DEFAULT), seconds)


def grip_point(character, side):
    key = (character, side)
    if key in GRIPS:
        return GRIPS[key]
    holder, bone, grip = RIGS[character]["hands"][side]
    point = empty(f"{character}_grip_{side}")
    point.parent = holder
    if bone:
        point.parent_type = "BONE"
        point.parent_bone = bone
        point.location = grip_offset(holder, bone, grip)
    else:
        point.location = GLOVE
    GRIPS[key] = point
    return point


def finger_bones(rig, side):
    """[(pose bone, share of the curl)] of one hand, base to tip, thumb included."""
    suffix = "r" if side == "right" else "l"
    found = []
    for finger in (*FINGERS, "thumb"):
        share = THUMB_SHARE if finger == "thumb" else 1.0
        for index, segment in enumerate(SEGMENT_SHARE):
            bone = rig.pose.bones.get(f"{finger}_0{index + 1}_{suffix}")
            if bone:
                found.append((bone, share * segment))
    return found


def curl_axis(bone):
    """Axis (armature space) of the finger's natural bend: first segment × second segment."""
    first = bone
    while first.parent and first.parent.name[:-5] == first.name[:-5]:
        first = first.parent
    child = first.children[0] if first.children else None
    along = first.bone.tail_local - first.bone.head_local
    if child is None:
        return Vector((1, 0, 0))
    after = child.bone.tail_local - child.bone.head_local
    axis = along.cross(after)
    return axis.normalized() if axis.length > 1e-6 else Vector((1, 0, 0))


def curl(character, side, amount, seconds):
    """Keys the fingers of a hand `amount` degrees closed at `seconds` (0 = relaxed)."""
    holder, bone, _ = RIGS[character]["hands"][side]
    if not bone or holder.type != "ARMATURE" or not holder.pose.bones.get("index_01_r"):
        return
    for pose_bone, share in finger_bones(holder, side):
        pose_bone.rotation_mode = "QUATERNION"
        rest = pose_bone.bone.matrix_local.to_quaternion()
        turn = Quaternion(curl_axis(pose_bone), math.radians(amount * share))
        pose_bone.rotation_quaternion = rest.inverted() @ turn @ rest
        pose_bone.keyframe_insert("rotation_quaternion", frame=frame(seconds))


def pose_arm(character, side, pose, seconds):
    """Keys the arm of one side in `pose` ({} = the motion's rest) at `seconds`."""
    joints = RIGS[character]["joints"]
    end = motion_side(side)
    for joint in ("shoulder", "elbow"):
        name = f"{joint}_{end}"
        angles = pose.get(joint, motion.REST.get(name, (0, 0, 0)))
        joints[name].rotation_euler = degrees(angles)
        joints[name].keyframe_insert("rotation_euler", frame=frame(seconds))


def hold(thing, held):
    """Puts `held` in its character's hand: in the palm, fingers closed, arm in holding pose."""
    character, side = thing["parent"], thing["hold"]
    held.parent = grip_point(character, side)
    held.matrix_parent_inverse.identity()
    held.location = (0, 0, 0)
    pose_arm(character, side, HOLD_POSE, 0)
    grasp(character, side, held, thing["kind"], 0)


def heading_toward(root, other):
    """Yaw that turns a character (facing -y) toward another one."""
    here = root.matrix_world.translation
    there = other.matrix_world.translation
    return math.atan2(there.x - here.x, -(there.y - here.y))


def key_yaw(root, yaw, seconds):
    root.rotation_euler.z = yaw
    root.keyframe_insert("rotation_euler", index=2, frame=frame(seconds))


def face_each_other(giver, receiver, start, turned):
    bpy.context.scene.frame_set(frame(start))
    give_root = RIGS[giver]["root"]
    take_root = RIGS[receiver]["root"]
    give_yaw = heading_toward(give_root, take_root)
    take_yaw = heading_toward(take_root, give_root)
    key_yaw(give_root, give_root.rotation_euler.z, start)
    key_yaw(take_root, take_root.rotation_euler.z, start)
    key_yaw(give_root, give_yaw, turned)
    key_yaw(take_root, take_yaw, turned)


def switch_hands(held, giver_grip, receiver_grip, handoff):
    """The object follows the giver's palm, then the receiver's (constant influence keys)."""
    held.parent = None
    held.location = (0, 0, 0)
    held.rotation_euler = (0, 0, 0)
    edit = bpy.context.preferences.edit
    previous = edit.keyframe_new_interpolation_type
    edit.keyframe_new_interpolation_type = "CONSTANT"
    for target, before, after in ((giver_grip, 1.0, 0.0), (receiver_grip, 0.0, 1.0)):
        link = held.constraints.new("CHILD_OF")
        link.target = target
        link.inverse_matrix.identity()
        link.influence = before
        link.keyframe_insert("influence", frame=1)
        link.influence = after
        link.keyframe_insert("influence", frame=frame(handoff))
    edit.keyframe_new_interpolation_type = previous


def free_hand(data, character, given):
    """The receiving hand: the right one, or the left when the right already holds something."""
    for item in data["objects"]:
        busy = item["parent"] == character and item.get("hold") == "right"
        if busy and item["id"] != given:
            return "left"
    return "right"


def hand_over(action, data, objects):
    """`action["target"]` (a held object) goes from its holder to `action["to"]`'s hand
    (`action["hand"]`, or the free one)."""
    thing = None
    for item in data["objects"]:
        if item["id"] == action["target"]:
            thing = item
    receiver = action.get("to", "")
    if not thing or not thing.get("hold") or receiver not in RIGS:
        return
    giver, side = thing["parent"], thing["hold"]
    taking = action.get("hand") or free_hand(data, receiver, thing["id"])
    start, end = action["start"], action["end"]
    turned = start + (end - start) * TURN_SHARE
    handoff = (start + end) / 2
    held = objects[thing["id"]]
    face_each_other(giver, receiver, start, turned)
    pose_arm(giver, side, HOLD_POSE, turned)
    pose_arm(giver, side, REACH_POSE, handoff)
    pose_arm(giver, side, {}, end)
    pose_arm(receiver, taking, {}, turned)
    pose_arm(receiver, taking, REACH_POSE, handoff)
    pose_arm(receiver, taking, HOLD_POSE, end)
    grasp(giver, side, held, thing["kind"], handoff)
    curl(giver, side, 0, handoff + 0.3)
    curl(receiver, taking, 0, turned)
    grasp(receiver, taking, held, thing["kind"], handoff + 0.2)
    switch_hands(held, grip_point(giver, side), grip_point(receiver, taking), handoff)
