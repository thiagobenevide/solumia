"""Foley for 3D scenes, synthesized from the animation itself (no sample packs, no licenses).

Papers (docs/research, problem procedural-audio):
- FoleyAutomatic (van den Doel, Kry & Pai 2001): the simulation's contact events drive the sound,
  so it is in sync by construction: footstep times come from the walk cycle (scene3d_motion).
- Modeling Bill's gait (Cook 2002): a step is a heel strike then a ball strike, with a ground
  texture whose grain depends on the material.
- PhISM (Cook 1997): granular ground (gravel, dust) as random particle collisions through a
  resonant filter, the collision rate decaying after the impact.
- Physically based footsteps (Turchet et al. 2010): impact + friction driven by the ground force:
  a heavier, faster step is louder and has more grains.

On the Moon there is no air: what an astronaut hears is conducted through the boot and the suit,
so steps are low thuds and a muffled crunch, no echo, over the backpack (PLSS) fan's hum.
"""
import math
import subprocess
import wave

import numpy as np

from esteira import scene3d_motion as motion

RATE = 48000
BALL_DELAY = 0.09  # seconds from heel to ball strike
GROUND_SOUND = {  # thump Hz, grain band Hz, grains per step, conducted (no air) cutoff Hz
    "moon": {"thump": 62, "band": (500, 2200), "grains": 90, "cutoff": 900},
    "earth": {"thump": 85, "band": (1500, 6500), "grains": 140, "cutoff": 16000},
}
FAN_HZ = 118  # PLSS fan hum heard inside the suit
FAN_LEVEL = 0.012
PEAK = 0.8


def contacts(data):
    """[(time, force)]: every foot strike of every walk action (heel strikes of the cycle)."""
    gravity = "moon" if data.get("ground") == "moon" else "earth"
    _, cycle, _, _, _ = motion.gait(gravity)
    strikes = []
    for action in data.get("actions", []):
        if action["kind"] != "walk":
            continue
        step = cycle / 2  # lift = bounce·|sin(phase)| touches zero twice per cycle
        time = action["start"] + step
        while time < action["end"] - 0.05:
            strikes.append((time, action.get("strength", 1.0)))
            time += step
    strikes.sort()
    return strikes


def band(signal, low, high):
    """Band-pass by spectrum mask with soft edges (numpy only)."""
    spectrum = np.fft.rfft(signal)
    freqs = np.fft.rfftfreq(len(signal), 1 / RATE)
    rise = 1 / (1 + (low / np.maximum(freqs, 1.0)) ** 4)
    fall = 1 / (1 + (freqs / high) ** 4)
    return np.fft.irfft(spectrum * rise * fall, len(signal))


def thump(length, frequency, rng):
    """Heel or ball impact: a decaying low tone with a short noise transient."""
    t = np.arange(int(length * RATE)) / RATE
    tone = np.sin(2 * math.pi * frequency * t * (1 + 0.6 * np.exp(-t * 40)))
    body = tone * np.exp(-t * 28)
    hit = rng.standard_normal(len(t)) * np.exp(-t * 180) * 0.5
    return body + band(hit, 40, frequency * 6)


def grains(length, count, low, high, rng):
    """PhISM: `count` particle collisions, their rate decaying after the strike."""
    size = int(length * RATE)
    out = np.zeros(size)
    times = rng.exponential(length / 4, count)
    for when in times:
        start = int(when * RATE)
        if start >= size - 64:
            continue
        click = rng.standard_normal(64) * np.exp(-np.arange(64) / 9)
        out[start:start + 64] += click * rng.uniform(0.2, 1.0)
    return band(out, low, high)


def footstep(ground, force, rng):
    shape = GROUND_SOUND[ground]
    length = 0.45
    size = int(length * RATE)
    out = np.zeros(size)
    heel = thump(0.3, shape["thump"], rng) * force
    ball = thump(0.25, shape["thump"] * 1.3, rng) * 0.6 * force
    out[:len(heel)] += heel
    delay = int(BALL_DELAY * RATE)
    out[delay:delay + len(ball)] += ball[:size - delay]
    crunch = grains(length, int(shape["grains"] * force), *shape["band"], rng)
    out += crunch * 0.35 * force
    return out


def suit_hum(size, rng):
    t = np.arange(size) / RATE
    hum = np.sin(2 * math.pi * FAN_HZ * t) + 0.4 * np.sin(2 * math.pi * FAN_HZ * 2 * t)
    air = band(rng.standard_normal(size), 200, 1200) * 0.6
    return (hum * 0.5 + air) * FAN_LEVEL


def mix(data, seconds, seed=7):
    """Mono track of the whole scene: steps at their contacts (+ suit hum on the Moon)."""
    ground = data.get("ground", "none")
    size = int(seconds * RATE)
    out = np.zeros(size)
    rng = np.random.default_rng(seed)
    kind = "moon" if ground == "moon" else "earth"
    if ground != "none":
        for time, force in contacts(data):
            step = footstep(kind, force, rng)
            start = int(time * RATE)
            end = min(size, start + len(step))
            if start < size:
                out[start:end] += step[:end - start]
    if ground == "moon":
        out = band(out, 30, GROUND_SOUND["moon"]["cutoff"])  # no air: only the conducted band
        out += suit_hum(size, rng)
    loudest = np.max(np.abs(out)) if size else 0.0
    if loudest > 0:
        out *= PEAK / loudest
    return out


def write_wav(samples, path):
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(data.tobytes())
    return path


def make_streamable(video):
    """Moves the moov atom to the front so the browser starts playing before the download ends."""
    output = video.with_name(video.stem + ".fast.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-c", "copy",
                    "-movflags", "+faststart", str(output)], check=True)
    output.replace(video)
    return video


def add_to_video(data, video):
    """Synthesizes the scene's Foley and muxes it into the video (video stream copied)."""
    if not contacts(data) and data.get("ground") != "moon":
        return None
    track = write_wav(mix(data, data["duration"]), video.with_suffix(".wav"))
    output = video.with_name(video.stem + ".sound.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(track),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    "-movflags", "+faststart", str(output)],
                   check=True)
    output.replace(video)
    track.unlink()
    return video
