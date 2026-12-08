"""Logos and objects held in the presenter's hands ("IA, coloca na minha mão a logo do Canva").

Phase 9.5 of docs/research/ROADMAP.md (papers in docs/research/narration-to-animation):
- RealityTalk / Interactive Body-Driven Graphics: the graphic is bound to the tracked hand and
  appears when it is asked for;
- MediaPipe Hands: 21 landmarks per hand, on the CPU, per frame;
- 1€ filter (Casiez et al., CHI 2012): adaptive low-pass, steady when the hand rests, no lag when it
  moves (the jitter of raw landmarks would make the logo shake).

The commands come from `voice_commands` (`<ep>/commands.json`, kind hand_overlay, `at` in seconds
of the edited narration = the clock of the cut camera). `with_hands` makes `camera.hands.mp4` next
to the cut camera and the studio uses it in its place.
"""
import json
import math
import subprocess

import numpy as np

from esteira.project import CACHE, DATA

MODEL = DATA / "models" / "hand_landmarker.task"
ICONS = "https://cdn.jsdelivr.net/npm/simple-icons@latest"
LOGOS = CACHE / "logos"
SECONDS = 5.0  # how long a hand object stays when no duration was said
POP = 0.25  # seconds of the scale-in / fade-out
HOLD = 8  # frames a lost hand keeps its object before it fades
SIZE = 1.9  # object diameter in palm lengths (wrist → middle-finger knuckle)
LIFT = 0.6  # object center this many diameters above the palm center
PALM = (0, 5, 9, 13, 17)  # landmarks whose mean is the palm center
FILTER = {"min_cutoff": 1.0, "beta": 0.004}  # 1€ filter for pixel coordinates
BRAND_FALLBACK = {"canva": "00C4CC"}  # brands whose icon exists but are missing from the data file
DROP_WORDS = ("logo", "logotipo", "icon", "the", "brand", "marca", "do", "da", "de")


# ---------------------------------------------------------------- 1€ filter

def smoothing_factor(rate, cutoff):
    tau = 1.0 / (2 * math.pi * cutoff)
    return 1.0 / (1.0 + tau * rate)


class OneEuro:
    """Casiez, Roussel & Vogel 2012: cutoff grows with speed (beta), so slow motion is smoothed and
    fast motion follows without lag."""

    def __init__(self, rate, min_cutoff=1.0, beta=0.0, d_cutoff=1.0):
        self.rate = rate
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.value = None
        self.speed = 0.0

    def __call__(self, value):
        if self.value is None:
            self.value = value
            return value
        raw_speed = (value - self.value) * self.rate
        alpha_d = smoothing_factor(self.rate, self.d_cutoff)
        self.speed = alpha_d * raw_speed + (1 - alpha_d) * self.speed
        cutoff = self.min_cutoff + self.beta * abs(self.speed)
        alpha = smoothing_factor(self.rate, cutoff)
        self.value = alpha * value + (1 - alpha) * self.value
        return self.value


# ---------------------------------------------------------------- logos

def slug(name):
    """'Canva logo' → 'canva', 'YouTube' → 'youtube' (Simple Icons slugs)."""
    words = []
    for word in name.lower().replace("+", " plus ").replace(".", " dot ").split():
        if word not in DROP_WORDS:
            words.append(word)
    text = "".join(words)
    kept = []
    for char in text:
        if char.isalnum():
            kept.append(char)
    return "".join(kept)


def brand_colors():
    path = LOGOS / "simple-icons.json"
    if not path.exists():
        LOGOS.mkdir(parents=True, exist_ok=True)
        path.write_bytes(fetch(f"{ICONS}/data/simple-icons.json"))
    colors = dict(BRAND_FALLBACK)
    for item in json.loads(path.read_text()):
        colors[item.get("slug") or slug(item["title"])] = item["hex"]
    return colors


def fetch(url):
    import urllib.request
    request = urllib.request.Request(url, headers={"User-Agent": "solumia-hand-overlay"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return answer.read()


def logo_image(name, diameter):
    """RGBA badge: white disc, brand-colored logo, soft shadow. None if the brand is unknown."""
    import cairosvg
    from PIL import Image, ImageDraw, ImageFilter
    key = slug(name)
    path = LOGOS / f"{key}.svg"
    if not path.exists():
        LOGOS.mkdir(parents=True, exist_ok=True)
        try:
            path.write_bytes(fetch(f"{ICONS}/icons/{key}.svg"))
        except OSError:
            return None
    color = brand_colors().get(key, "111111")
    svg = path.read_text().replace("<svg ", f'<svg fill="#{color}" ', 1)
    inner = int(diameter * 0.62)
    png = cairosvg.svg2png(bytestring=svg.encode(), output_width=inner, output_height=inner)
    import io
    logo = Image.open(io.BytesIO(png)).convert("RGBA")
    pad = int(diameter * 0.12)
    canvas = Image.new("RGBA", (diameter + 2 * pad, diameter + 2 * pad), (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((pad, pad + pad // 2, pad + diameter, pad // 2 + pad + diameter),
                                   fill=(0, 0, 0, 110))
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(pad / 2)))
    ImageDraw.Draw(canvas).ellipse((pad, pad, pad + diameter, pad + diameter),
                                   fill=(255, 255, 255, 245))
    offset = pad + (diameter - inner) // 2
    canvas.alpha_composite(logo, (offset, offset))
    return np.array(canvas)


# ---------------------------------------------------------------- hands

def palm(points, width, height):
    """(center x, center y, palm length) in pixels from 21 normalized landmarks."""
    x = 0.0
    y = 0.0
    for index in PALM:
        x += points[index].x
        y += points[index].y
    x = x / len(PALM) * width
    y = y / len(PALM) * height
    dx = (points[9].x - points[0].x) * width
    dy = (points[9].y - points[0].y) * height
    return x, y, math.hypot(dx, dy)


def assign(hands, mirrored):
    """{'left': palm, 'right': palm} from the presenter's point of view. With two hands the image
    side decides (unmirrored camera: the presenter's right hand is on the image's left); with one,
    the MediaPipe label, which assumes a mirrored (selfie) image."""
    sides = {}
    if len(hands) >= 2:
        ordered = sorted(hands[:2], key=lambda hand: hand[1][0])
        first, second = ("left", "right") if mirrored else ("right", "left")
        sides[first] = ordered[0][1]
        sides[second] = ordered[1][1]
        return sides
    for label, place in hands:
        side = label.lower()
        if not mirrored:
            side = "right" if side == "left" else "left"
        sides[side] = place
    return sides


def detect(landmarker, frame, stamp_ms):
    import mediapipe as mp
    height, width = frame.shape[:2]
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame[:, :, ::-1].copy())
    result = landmarker.detect_for_video(image, stamp_ms)
    hands = []
    for points, handed in zip(result.hand_landmarks, result.handedness, strict=False):
        hands.append((handed[0].category_name, palm(points, width, height)))
    return hands


def landmarker():
    from mediapipe.tasks.python import BaseOptions, vision
    options = vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(MODEL)), num_hands=2,
        running_mode=vision.RunningMode.VIDEO, min_hand_detection_confidence=0.5,
        min_tracking_confidence=0.5)
    return vision.HandLandmarker.create_from_options(options)


# ---------------------------------------------------------------- compositing

def envelope(time, start, end):
    """0→1 pop at the start, 1→0 at the end (ease-out back for the pop)."""
    if time < start or time > end:
        return 0.0
    rise = min(1.0, (time - start) / POP)
    fall = min(1.0, (end - time) / POP)
    overshoot = 1 + 0.15 * math.sin(math.pi * rise)
    return min(rise * overshoot, fall)


def paste(frame, badge, center_x, center_y, scale, opacity):
    """Alpha-blends `badge` (RGBA) scaled by `scale`, centered, clipped at the frame edges."""
    import cv2
    size = int(badge.shape[0] * scale)
    if size < 4 or opacity <= 0:
        return
    art = cv2.resize(badge, (size, size), interpolation=cv2.INTER_AREA)
    left = int(center_x - size / 2)
    top = int(center_y - size / 2)
    height, width = frame.shape[:2]
    x0, y0 = max(0, left), max(0, top)
    x1, y1 = min(width, left + size), min(height, top + size)
    if x0 >= x1 or y0 >= y1:
        return
    piece = art[y0 - top:y1 - top, x0 - left:x1 - left]
    alpha = piece[:, :, 3:4].astype(np.float32) / 255.0 * opacity
    colors = piece[:, :, 2::-1].astype(np.float32)  # RGBA → BGR
    region = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (alpha * colors + (1 - alpha) * region).astype(np.uint8)


class Tracker:
    """One hand side: filtered palm, last seen frame, the badge to show."""

    def __init__(self, fps):
        self.filters = []
        for _ in range(3):
            self.filters.append(OneEuro(fps, FILTER["min_cutoff"], FILTER["beta"]))
        self.place = None
        self.missing = HOLD + 1

    def update(self, place):
        if place is None:
            self.missing += 1
            return
        smoothed = []
        for value, one_euro in zip(place, self.filters, strict=True):
            smoothed.append(one_euro(value))
        self.place = tuple(smoothed)
        self.missing = 0

    def visible(self):
        return self.place is not None and self.missing <= HOLD


def windows(commands):
    """[(start, end, {'left': name, 'right': name})] of the hand commands placed on the clock."""
    found = []
    for command in commands:
        action = command.get("action") or {}
        if action.get("kind") != "hand_overlay" or command.get("at") is None:
            continue
        objects = {}
        if action.get("left_hand"):
            objects["left"] = action["left_hand"]
        if action.get("right_hand"):
            objects["right"] = action["right_hand"]
        if objects:
            seconds = action.get("seconds") or SECONDS
            found.append((command["at"], command["at"] + seconds, objects))
    return found


def render(source, output, spans, mirrored=False):
    """Copies `source` to `output` (video only) drawing each span's objects on the tracked hands."""
    import cv2
    capture = cv2.VideoCapture(str(source))
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    encoder = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s",
         f"{width}x{height}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "18", "-pix_fmt", "yuv420p", str(output)], stdin=subprocess.PIPE)
    badges = {}
    trackers = {"left": Tracker(fps), "right": Tracker(fps)}
    detector = landmarker()
    index = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        time = index / fps
        active = []
        for start, end, objects in spans:
            if start - 0.5 <= time <= end:
                active.append((start, end, objects))
        if active:
            draw(frame, detector, time, active, trackers, badges, mirrored)
        encoder.stdin.write(frame.tobytes())
        index += 1
    capture.release()
    encoder.stdin.close()
    encoder.wait()
    detector.close()
    return output


def draw(frame, detector, time, active, trackers, badges, mirrored):
    sides = assign(detect(detector, frame, int(time * 1000)), mirrored)
    for side, tracker in trackers.items():
        tracker.update(sides.get(side))
    for start, end, objects in active:
        strength = envelope(time, start, end)
        for side, name in objects.items():
            tracker = trackers[side]
            if strength <= 0 or not tracker.visible():
                continue
            if name not in badges:
                badges[name] = logo_image(name, 256)
            if badges[name] is None:
                continue
            x, y, length = tracker.place
            diameter = SIZE * length
            fade = 1.0 - max(0, tracker.missing) / (HOLD + 1)
            scale = diameter / 256 * strength
            paste(frame, badges[name], x, y - LIFT * diameter, scale, min(1.0, strength) * fade)


def with_hands(project, camera_video):
    """The cut camera with the hand objects asked for by voice, or the camera itself if none."""
    from esteira import voice_commands
    spans = windows(voice_commands.load(project))
    if not spans:
        return camera_video
    output = camera_video.with_name("camera.hands.mp4")
    mark = output.with_suffix(".json")
    key = {"spans": spans, "camera": camera_video.stat().st_mtime_ns}
    if output.exists() and mark.exists() and json.loads(mark.read_text()) == json.loads(
            json.dumps(key)):
        return output
    mirrored = bool(project.cfg.get("apresentador", {}).get("espelhada", False))
    render(camera_video, output, spans, mirrored)
    mark.write_text(json.dumps(key))
    print(f"  hand objects: {len(spans)} request(s) → {output.name}")
    return output
