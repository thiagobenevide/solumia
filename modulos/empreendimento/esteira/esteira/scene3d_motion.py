"""Motion plans for the 3D actions: plain math, no Blender, so it is testable.

The local LLM picks named actions (`struggle`, `leak`, `orbit`...) with a start, an end and a
strength; these functions turn them into timed poses and positions, and `scene3d_actions` writes
them as keyframes. Angles are in degrees, positions are (x, y, z) tuples, times in seconds.
"""
import math
import random

JOINTS = ("neck", "shoulder_l", "shoulder_r", "elbow_l", "elbow_r", "hip_l", "hip_r", "knee_l",
          "knee_r")
# Positive y on a left shoulder raises the arm sideways (right shoulder: negative); positive x on
# the neck tilts the head forward; positive x on a knee bends it backward like a real knee.
REST = {"shoulder_l": (0, 8, 0), "shoulder_r": (0, -8, 0)}
LIMP = {"neck": (24, 0, 6), "shoulder_l": (14, 32, 0), "shoulder_r": (18, -28, 0),
        "elbow_l": (-28, 0, 0), "elbow_r": (-22, 0, 0), "hip_l": (-6, 9, 0), "hip_r": (4, -9, 0),
        "knee_l": (24, 0, 0), "knee_r": (16, 0, 0)}
STRUGGLE_STEP = 0.3  # seconds between two struggle poses
LEAK_LIFE = 1.6  # seconds a leak particle is visible
ORBIT_STEP = 0.5


def pose(values):
    """Full pose: every joint, missing ones at zero."""
    full = {}
    for joint in JOINTS:
        full[joint] = tuple(values.get(joint, (0, 0, 0)))
    return full


def scaled(values, strength):
    out = {}
    for joint, angles in values.items():
        out[joint] = (angles[0] * strength, angles[1] * strength, angles[2] * strength)
    return out


def struggle_poses(start, end, strength=1.0, seed=7):
    """[(time, pose)] of flailing limbs every STRUGGLE_STEP seconds, ending back near rest."""
    rng = random.Random(seed)
    poses = [(start, pose(REST))]
    time = start + STRUGGLE_STEP
    while time < end:
        reach = rng.uniform(25, 85)
        values = {"shoulder_l": (rng.uniform(-70, 40), reach, 0),
                  "shoulder_r": (rng.uniform(-70, 40), -rng.uniform(25, 85), 0),
                  "elbow_l": (rng.uniform(-80, -10), 0, 0),
                  "elbow_r": (rng.uniform(-80, -10), 0, 0),
                  "hip_l": (rng.uniform(-30, 30), rng.uniform(0, 12), 0),
                  "hip_r": (rng.uniform(-30, 30), -rng.uniform(0, 12), 0),
                  "knee_l": (rng.uniform(0, 45), 0, 0),
                  "knee_r": (rng.uniform(0, 45), 0, 0),
                  "neck": (rng.uniform(-15, 15), 0, rng.uniform(-12, 12))}
        poses.append((round(time, 3), pose(scaled(values, strength))))
        time += STRUGGLE_STEP
    poses.append((end, pose(REST)))
    return poses


def limp_poses(start, end, strength=1.0):
    """[(time, pose)] from rest to a limp, unconscious body: arms float up, head drops."""
    return [(start, pose(REST)), (end, pose(scaled(LIMP, strength)))]


def sway(start, end, strength=1.0):
    """[(time, rotation offset)] of a gentle weightless sway, one turn of the cycle per second."""
    keys = []
    time = start
    step = 0
    while time <= end + 1e-6:
        phase = step % 4
        signs = ((0, 0, 0), (1, -1, 1), (0, 0, 0), (-1, 1, -1))[phase]
        offset = (4 * strength * signs[0], 3 * strength * signs[1], 6 * strength * signs[2])
        keys.append((round(time, 3), offset))
        time += 1.0
        step += 1
    return keys


def tumble(strength=1.0):
    """Rotation added over a `spin`: mostly around the vertical axis, a little head over heels."""
    return (40 * strength, 15 * strength, 90 * strength)


def normalized(vector):
    length = math.sqrt(vector[0] ** 2 + vector[1] ** 2 + vector[2] ** 2)
    if length < 1e-6:
        return (0.0, -1.0, 0.0)
    return (vector[0] / length, vector[1] / length, vector[2] / length)


def drift_end(location, direction, strength, seconds):
    unit = normalized(direction)
    distance = 0.35 * strength * seconds
    return (location[0] + unit[0] * distance, location[1] + unit[1] * distance,
            location[2] + unit[2] * distance)


def leak_particles(start, end, strength=1.0, direction=(0, -1, 0), seed=11):
    """Gas/fluid escaping a breach: [{t0, t1, offset, size}], offset = travel from the breach."""
    rng = random.Random(seed)
    count = max(3, min(20, round(8 * strength)))
    unit = normalized(direction)
    speed = 0.9 * max(0.3, strength)
    span = max(0.1, end - start)
    particles = []
    for index in range(count):
        t0 = start + span * index / count
        offset = []
        for axis in range(3):
            offset.append((unit[axis] * speed + rng.uniform(-0.35, 0.35)) * LEAK_LIFE)
        particles.append({"t0": round(t0, 3), "t1": round(t0 + LEAK_LIFE, 3),
                          "offset": tuple(offset), "size": rng.uniform(0.025, 0.05)})
    return particles


def orbit_points(eye, target, degrees, start, end):
    """[(time, camera position)] turning around the vertical axis through the target."""
    radius_x = eye[0] - target[0]
    radius_y = eye[1] - target[1]
    points = []
    steps = max(1, math.ceil((end - start) / ORBIT_STEP))
    for index in range(steps + 1):
        angle = math.radians(degrees * index / steps)
        x = radius_x * math.cos(angle) - radius_y * math.sin(angle)
        y = radius_x * math.sin(angle) + radius_y * math.cos(angle)
        time = start + (end - start) * index / steps
        points.append((round(time, 3), (target[0] + x, target[1] + y, eye[2])))
    return points


def toward(eye, target, share):
    """The point `share` of the way from the eye to the target (negative: moves away)."""
    return (eye[0] + (target[0] - eye[0]) * share, eye[1] + (target[1] - eye[1]) * share,
            eye[2] + (target[2] - eye[2]) * share)


def pulses(start, end, strength=1.0):
    """[(time, emission)] blinking twice per second, for warning lights and highlights."""
    keys = []
    time = start
    high = True
    while time <= end + 1e-6:
        keys.append((round(time, 3), 5.0 * strength if high else 0.0))
        time += 0.25
        high = not high
    return keys


# ---------------------------------------------------------------- walking

GRAVITY = {"earth": 9.81, "moon": 1.62}
LEG = 1.0  # meters, hip height of the astronaut prefab
FROUDE = 0.25  # preferred walking speed: same Froude number in any gravity (Kram et al. 1997)
GAIT = {"earth": {"step": 0.75, "bounce": 0.03, "swing": 24, "knee": 35},
        "moon": {"step": 0.6, "bounce": 0.12, "swing": 30, "knee": 45}}  # lunar lope: higher hops
WALK_KEYS = 8  # poses per gait cycle


def gait(gravity="earth"):
    """(speed m/s, cycle seconds, bounce m, hip swing deg, knee bend deg) for a gravity."""
    name = gravity if gravity in GAIT else "earth"
    speed = math.sqrt(FROUDE * GRAVITY[name] * LEG)
    shape = GAIT[name]
    cycle = 2 * shape["step"] / speed
    return speed, cycle, shape["bounce"], shape["swing"], shape["knee"]


def walk_poses(start, end, strength=1.0, gravity="earth"):
    """Phase-driven walk cycle (PFNN's phase variable, hand-tuned curves). Returns (poses, path):
    poses [(time, {joint: degrees})]; path [(time, forward meters, lift meters)] for the root.
    Hips swing in opposition, the knee of the swinging leg bends, arms counter-swing."""
    speed, cycle, bounce, swing, knee = gait(gravity)
    speed *= strength
    poses = []
    path = []
    count = max(2, int((end - start) / cycle * WALK_KEYS))
    for index in range(count + 1):
        time = start + (end - start) * index / count
        phase = 2 * math.pi * (time - start) / cycle
        wave = math.sin(phase)
        values = {"hip_l": (-swing * wave, 0, 0), "hip_r": (swing * wave, 0, 0),
                  "knee_l": (knee * max(0.0, wave), 0, 0),
                  "knee_r": (knee * max(0.0, -wave), 0, 0),
                  "shoulder_l": (swing * 0.7 * wave, REST["shoulder_l"][1], 0),
                  "shoulder_r": (-swing * 0.7 * wave, REST["shoulder_r"][1], 0)}
        poses.append((time, pose(values)))
        path.append((time, speed * (time - start), bounce * abs(wave)))
    return poses, path
