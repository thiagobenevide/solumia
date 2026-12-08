"""Glass-to-glass latency bench: `python3 -m capture.latency <mode>`
(or `infra/scripts/capture_latency`).

A frame carries its own birth time as a visual code (5x4 grid: 16 bits of the monotonic clock in ms,
Gray coded, plus a 4-bit checksum). Every stage runs on this PC, so one clock serves both ends
and no clock sync is needed. Method from "Latency contributors in WebRTC-based remote control
system" (docs/research/phone-streaming): stamp at the source, read at each stage, subtract.

    send     fake phone: coded frames -> x264 zerolatency -> MPEG-TS/UDP (default: studio port 5602)
    screen   full-screen code window for the phone camera to film (real glass-to-glass)
    measure  reads an MPEG-TS/UDP port, decodes the code of each frame and prints now - birth
    baseline send + measure on a private port: the bench's own cost, to subtract from the others

Results are appended to `$AGENT_DATA/recordings/studio/latency.jsonl`.
See LATENCY.md (step-by-step guide).
"""

from __future__ import annotations

import argparse
import json
import os
import select
import subprocess
import sys
import threading
import time
from datetime import datetime

from .model import PHONE_PORT, PREVIEW_PORT, studio_dir

COLUMNS = 5
ROWS = 4
DATA_BITS = 16
CHECK_BITS = 4
WRAP = 1 << DATA_BITS
# fraction of the code width/height taken by the white frame around the grid
BORDER = 0.06
INNER_START = 0.12
INNER_END = 0.88
# a decoded age above this is a wrapped or misread code, not a real latency
MAX_AGE_MS = 10_000
MEASURE_WIDTH = 192
MEASURE_HEIGHT = 108
BASELINE_PORT = 5690


def now_ms() -> int:
    return time.monotonic_ns() // 1_000_000


# ---------------------------------------------------------------- code


def to_gray(value: int) -> int:
    return value ^ (value >> 1)


def from_gray(value: int) -> int:
    result = value
    shift = value >> 1
    while shift:
        result ^= shift
        shift >>= 1
    return result


def checksum(data: int) -> int:
    return bin(data).count("1") % (1 << CHECK_BITS)


def encode(stamp_ms: int) -> list[int]:
    """Grid bits, row by row: 16 Gray-coded data bits, then the checksum."""
    data = to_gray(stamp_ms % WRAP)
    word = data | (checksum(data) << DATA_BITS)
    bits = []
    for index in range(COLUMNS * ROWS):
        bits.append((word >> index) & 1)
    return bits


def decode(bits: list[int]) -> int | None:
    word = 0
    for index, bit in enumerate(bits):
        word |= bit << index
    data = word & (WRAP - 1)
    if word >> DATA_BITS != checksum(data):
        return None
    return from_gray(data)


def age(stamp: int, now: int) -> int | None:
    """Milliseconds since the stamp (stamps wrap every 65.5 s)."""
    value = (now - stamp) % WRAP
    if value > MAX_AGE_MS:
        return None
    return value


# ---------------------------------------------------------------- drawing (gray8, no numpy)


def cell_box(column: int, row: int) -> tuple[float, float, float, float]:
    """Cell rectangle in code coordinates (0..1), with a gap between cells."""
    width = (INNER_END - INNER_START) / COLUMNS
    height = (INNER_END - INNER_START) / ROWS
    left = INNER_START + column * width + width * 0.1
    top = INNER_START + row * height + height * 0.1
    return left, top, width * 0.8, height * 0.8


def bright_spans(bits: list[int], row: int) -> list[tuple[float, float]]:
    """Horizontal white spans of one grid row, in code coordinates."""
    spans = []
    for column in range(COLUMNS):
        if bits[row * COLUMNS + column]:
            left, _top, width, _height = cell_box(column, row)
            spans.append((left, left + width))
    return spans


def paint_row(width: int, spans: list[tuple[float, float]], border: bool) -> bytes:
    line = bytearray(width)
    edge = max(1, round(width * BORDER))
    if border:
        for x in range(edge):
            line[x] = 255
            line[width - 1 - x] = 255
    for start, end in spans:
        for x in range(round(start * width), round(end * width)):
            line[x] = 255
    return bytes(line)


def render(stamp_ms: int, width: int, height: int) -> bytes:
    """Gray8 frame of the code filling the whole picture."""
    bits = encode(stamp_ms)
    edge = max(1, round(height * BORDER))
    full = bytes([255]) * width
    empty = paint_row(width, [], True)
    rows = []
    for row in range(ROWS):
        rows.append(paint_row(width, bright_spans(bits, row), True))
    out = bytearray()
    for y in range(height):
        if y < edge or y >= height - edge:
            out += full
            continue
        out += row_at(y / height, rows, empty)
    return bytes(out)


def row_at(position: float, rows: list[bytes], empty: bytes) -> bytes:
    for row in range(ROWS):
        _left, top, _width, cell_height = cell_box(0, row)
        if top <= position < top + cell_height:
            return rows[row]
    return empty


# ---------------------------------------------------------------- reading


def component_corners(frame: bytes, width: int, height: int, start: int, threshold: int,
                      seen: bytearray):
    """Corners (tl, tr, bl, br) and size of the 4-connected bright region holding `start`.

    Corners are the extreme pixels along the diagonals, so a frame filmed at an angle
    (a trapezoid) still gives its four real corners.
    """
    tl = tr = bl = br = divmod(start, width)[::-1]
    left, top, right, bottom = width, height, -1, -1
    stack = [start]
    seen[start] = 1
    while stack:
        index = stack.pop()
        y, x = divmod(index, width)
        left, right = min(left, x), max(right, x)
        top, bottom = min(top, y), max(bottom, y)
        if x + y < tl[0] + tl[1]:
            tl = (x, y)
        if x - y > tr[0] - tr[1]:
            tr = (x, y)
        if y - x > bl[1] - bl[0]:
            bl = (x, y)
        if x + y > br[0] + br[1]:
            br = (x, y)
        for other in neighbours(index, x, y, width, height):
            if not seen[other] and frame[other] >= threshold:
                seen[other] = 1
                stack.append(other)
    return (tl, tr, bl, br), right - left, bottom - top


def neighbours(index: int, x: int, y: int, width: int, height: int) -> list[int]:
    found = []
    if x > 0:
        found.append(index - 1)
    if x < width - 1:
        found.append(index + 1)
    if y > 0:
        found.append(index - width)
    if y < height - 1:
        found.append(index + width)
    return found


def candidate_boxes(frame: bytes, width: int, height: int, threshold: int) -> list:
    """Bright regions big enough to be the code (its white frame is one connected ring)."""
    seen = bytearray(width * height)
    boxes = []
    for index in range(width * height):
        if seen[index] or frame[index] < threshold:
            continue
        corners, box_width, box_height = component_corners(frame, width, height, index,
                                                           threshold, seen)
        if box_width >= 20 and box_height >= 16:
            boxes.append(corners)
    return boxes


def sample(frame: bytes, width: int, corners, u: float, v: float, threshold: int) -> int:
    """Pixel at (u, v) of the code, mapped bilinearly onto its four corners."""
    tl, tr, bl, br = corners
    top_x = tl[0] + u * (tr[0] - tl[0])
    top_y = tl[1] + u * (tr[1] - tl[1])
    bottom_x = bl[0] + u * (br[0] - bl[0])
    bottom_y = bl[1] + u * (br[1] - bl[1])
    x = round(top_x + v * (bottom_x - top_x))
    y = round(top_y + v * (bottom_y - top_y))
    return 1 if frame[y * width + x] >= threshold else 0


def has_border(frame: bytes, width: int, box, threshold: int) -> bool:
    inset = BORDER / 2
    for point in (0.25, 0.5, 0.75):
        for u, v in ((point, inset), (point, 1 - inset), (inset, point), (1 - inset, point)):
            if not sample(frame, width, box, u, v, threshold):
                return False
    return True


def read_box(frame: bytes, width: int, box, threshold: int) -> int | None:
    if not has_border(frame, width, box, threshold):
        return None
    bits = []
    for row in range(ROWS):
        for column in range(COLUMNS):
            left, top, cell_width, cell_height = cell_box(column, row)
            u = left + cell_width / 2
            v = top + cell_height / 2
            bits.append(sample(frame, width, box, u, v, threshold))
    return decode(bits)


# where the code was last found: tried first, so the region search runs only when the camera moves
last_box: dict = {}


def read_stamp(frame: bytes, width: int, height: int) -> int | None:
    """Finds the code (white frame on a darker margin) and returns its stamp, or None."""
    threshold = max((min(frame) + max(frame)) // 2, 40)
    known = last_box.get((width, height))
    if known is not None:
        stamp = read_box(frame, width, known, threshold)
        if stamp is not None:
            return stamp
    for box in candidate_boxes(frame, width, height, threshold):
        stamp = read_box(frame, width, box, threshold)
        if stamp is not None:
            last_box[(width, height)] = box
            return stamp
    return None


# ---------------------------------------------------------------- modes


def sender_command(port: int, width: int, height: int, fps: int) -> list[str]:
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "gray",
            "-s", f"{width}x{height}", "-framerate", str(fps), "-i", "pipe:0",
            "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-bf", "0",
            "-g", str(fps), "-pix_fmt", "yuv420p", "-muxdelay", "0", "-muxpreload", "0",
            "-flush_packets", "1", "-f", "mpegts", f"udp://127.0.0.1:{port}?pkt_size=1316"]


def run_sender(port: int, width: int, height: int, fps: int, stop: threading.Event) -> None:
    process = subprocess.Popen(sender_command(port, width, height, fps), stdin=subprocess.PIPE)
    period = 1.0 / fps
    next_frame = time.monotonic()
    try:
        while not stop.is_set():
            process.stdin.write(render(now_ms(), width, height))
            process.stdin.flush()
            next_frame += period
            time.sleep(max(0.0, next_frame - time.monotonic()))
    except BrokenPipeError:
        pass
    finally:
        process.stdin.close()
        process.wait()


def reader_command(port: int) -> list[str]:
    # reuse=1: the app preview may hold the port; the newest socket gets the packets while measuring
    source = f"udp://127.0.0.1:{port}?reuse=1&overrun_nonfatal=1&fifo_size=1000000"
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-fflags", "nobuffer",
            # probing only delays the start: at ~160 Mbps the first HEVC keyframe is tens of MB away
            "-flags", "low_delay", "-probesize", "50000000", "-analyzeduration", "3000000",
            # GPU decode: one CPU thread falls behind on 1440p HEVC; frame threads would add
            # one frame of delay per thread
            "-hwaccel", "auto", "-threads", "1", "-i", source,
            "-vf", f"scale={MEASURE_WIDTH}:{MEASURE_HEIGHT},format=gray", "-fps_mode",
            "passthrough", "-f", "rawvideo", "pipe:1"]


def read_frame(descriptor: int, size: int, end: float) -> bytes | None:
    """One raw frame from the reader, or None when the port stays silent until `end`."""
    data = bytearray()
    while len(data) < size:
        remaining = end - time.monotonic()
        if remaining <= 0:
            return None
        ready, _, _ = select.select([descriptor], [], [], remaining)
        if not ready:
            return None
        chunk = os.read(descriptor, size - len(data))
        if not chunk:
            return None
        data += chunk
    return bytes(data)


def percentile(values: list[int], fraction: float) -> int:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))]


def summary(ages: list[int], frames: int) -> dict:
    if not ages:
        return {"frames": frames, "decoded": 0}
    return {"frames": frames, "decoded": len(ages), "min_ms": min(ages),
            "median_ms": percentile(ages, 0.5), "p95_ms": percentile(ages, 0.95),
            "max_ms": max(ages)}


def print_line(prefix: str, result: dict) -> None:
    if not result.get("decoded"):
        print(f"{prefix}: {result['frames']} frames, no code read", flush=True)
        return
    print(f"{prefix}: median {result['median_ms']} ms, p95 {result['p95_ms']} ms, "
          f"min {result['min_ms']} ms ({result['decoded']}/{result['frames']} frames read)",
          flush=True)


def measure(port: int, seconds: float) -> dict:
    process = subprocess.Popen(reader_command(port), stdout=subprocess.PIPE)
    size = MEASURE_WIDTH * MEASURE_HEIGHT
    ages, window, frames, window_frames = [], [], 0, 0
    last = b""
    end = time.monotonic() + seconds
    tick = time.monotonic() + 1
    try:
        while time.monotonic() < end:
            frame = read_frame(process.stdout.fileno(), size, end)
            if frame is None:
                break
            arrived = now_ms()
            frames += 1
            window_frames += 1
            last = frame
            stamp = read_stamp(frame, MEASURE_WIDTH, MEASURE_HEIGHT)
            value = None if stamp is None else age(stamp, arrived)
            if value is not None:
                ages.append(value)
                window.append(value)
            if time.monotonic() >= tick:
                print_line(f"port {port}", summary(window, window_frames))
                window, window_frames = [], 0
                tick += 1
    except KeyboardInterrupt:
        pass
    finally:
        process.terminate()
        process.wait()
    save_frame(last)
    return summary(ages, frames)


def save_frame(frame: bytes) -> None:
    """Last frame seen, as PGM, to check what the reader got when no code is read."""
    if not frame:
        return
    folder = studio_dir()
    folder.mkdir(parents=True, exist_ok=True)
    header = f"P5 {MEASURE_WIDTH} {MEASURE_HEIGHT} 255\n".encode()
    (folder / "latency_last.pgm").write_bytes(header + frame)


def save(mode: str, port: int, label: str, result: dict) -> None:
    folder = studio_dir()
    folder.mkdir(parents=True, exist_ok=True)
    record = {"at": datetime.now().isoformat(timespec="seconds"), "mode": mode, "port": port,
              "label": label, **result}
    with (folder / "latency.jsonl").open("a") as handle:
        handle.write(json.dumps(record) + "\n")
    print_line(f"total ({label or mode})", result)
    print("saved to", folder / "latency.jsonl")


def command_send(args) -> None:
    print(f"sending code frames to udp 127.0.0.1:{args.port} (Ctrl+C stops)")
    stop = threading.Event()
    try:
        run_sender(args.port, args.width, args.height, args.fps, stop)
    except KeyboardInterrupt:
        stop.set()


def command_measure(args) -> None:
    save("measure", args.port, args.label, measure(args.port, args.seconds))


def command_baseline(args) -> None:
    stop = threading.Event()
    sender = threading.Thread(target=run_sender, daemon=True,
                              args=(BASELINE_PORT, args.width, args.height, args.fps, stop))
    sender.start()
    result = measure(BASELINE_PORT, args.seconds)
    stop.set()
    sender.join(timeout=3)
    save("baseline", BASELINE_PORT, args.label or "bench cost", result)


def command_screen(_args) -> None:
    from .latency_screen import show

    show()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="capture.latency", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="mode", required=True)
    send = commands.add_parser("send", help="fake phone stream")
    send.add_argument("--port", type=int, default=PHONE_PORT)
    measure_parser = commands.add_parser("measure", help="read the code on a UDP port")
    measure_parser.add_argument("--port", type=int, default=PREVIEW_PORT)
    measure_parser.add_argument("--label", default="")
    baseline = commands.add_parser("baseline", help="cost of the bench itself")
    baseline.add_argument("--label", default="")
    commands.add_parser("screen", help="full-screen code for the phone camera")
    for sub in (send, baseline):
        sub.add_argument("--width", type=int, default=640)
        sub.add_argument("--height", type=int, default=360)
        sub.add_argument("--fps", type=int, default=30)
    for sub in (measure_parser, baseline):
        sub.add_argument("--seconds", type=float, default=20)
    args = parser.parse_args(argv)
    handlers = {"send": command_send, "measure": command_measure, "baseline": command_baseline,
                "screen": command_screen}
    handlers[args.mode](args)


if __name__ == "__main__":
    main(sys.argv[1:])
