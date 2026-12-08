"""Moment-level B-roll (Phase 7 of docs/research/ROADMAP.md).

Every archive video gets a language description per 3-second window (LAVE: footage described in
language so an agent can edit by meaning), written once by the local vision model, one call per
clip. When a scene uses the clip, the window run that best matches the scene's search and spoken
text is chosen by EmbeddingGemma similarity (moment retrieval as in QVHighlights, over text
descriptions), so the scene starts at the right second instead of a fixed offset.
`./dark library moments --n 50` describes clips in batch; `media._prepare` describes on first use.
"""

import math
import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel, Field

from esteira import library
from esteira.ai import embeddings, local
from esteira.core import trace

WINDOW = 3.0
MAX_WINDOWS = 10
UNUSABLE = ("blurry", "black", "logo", "title card", "text only", "watermark")


class Moments(BaseModel):
    moments: list[str] = Field(min_length=1, max_length=MAX_WINDOWS)


def windows(duration):
    """[(start, end)] of WINDOW seconds covering the clip, overlapping when it does not divide
    evenly (a 5.7 s clip gets 0-3 and 2.7-5.7); long clips get MAX_WINDOWS spread windows."""
    if duration <= 0:
        return []
    if duration <= WINDOW:
        return [(0.0, round(duration, 2))]
    count = min(MAX_WINDOWS, math.ceil(duration / WINDOW))
    step = (duration - WINDOW) / (count - 1)
    spans = []
    for k in range(count):
        start = round(k * step, 2)
        spans.append((start, round(start + WINDOW, 2)))
    return spans


def extract_frame(video, second, target):
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-ss",
            f"{second:.2f}",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-vf",
            "scale=384:-2",
            str(target),
        ],
        check=False,
    )
    return target.exists()


def describe_video(item):
    """Describes and stores the moments of one archive video; returns how many were saved."""
    video = library.folder() / item["arquivo"]
    spans = windows(item.get("duracao") or 0)
    if not video.exists() or not spans:
        return 0
    with tempfile.TemporaryDirectory() as folder:
        frames = []
        kept = []
        for number, (start, end) in enumerate(spans):
            target = Path(folder) / f"f{number:02d}.jpg"
            if extract_frame(video, (start + end) / 2, target):
                frames.append(str(target))
                kept.append((start, end))
        if not frames:
            return 0
        step = round(kept[1][0] - kept[0][0], 1) if len(kept) > 1 else WINDOW
        text = local.prompt("library_moments", n=len(frames), janela=WINDOW, passo=step)
        answer = local.ask(
            text, Moments, model=local.VISION, images=frames, max_tokens=900, operation="library"
        )
    if answer is None or len(answer.moments) != len(kept):
        return 0
    rows = []
    for (start, end), description in zip(kept, answer.moments, strict=True):
        rows.append({"inicio": start, "fim": end, "descricao": description})
    library.save_moments(item["id"], rows)
    return len(rows)


def describe_all(limit=50):
    done = 0
    items = library.videos_without_moments(limit)
    for number, item in enumerate(items, 1):
        trace.step("moments", f"{number}/{len(items)} {item['id']}")
        if describe_video(item):
            done += 1
    return done


def usable(description):
    lowered = description.lower()
    return not any(word in lowered for word in UNUSABLE)


def best_start(mid, query, seconds, duration):
    """Start second of the best run of windows for the query, or None (keep the default offset)."""
    rows = library.moments(mid)
    if len(rows) < 2 or not query or not embeddings.available() or duration <= seconds:
        return None
    texts = []
    for row in rows:
        texts.append(row["descricao"])
    vectors = embeddings.vectors(texts)
    wanted = embeddings.vectors([query], prefix=embeddings.QUERY)
    if not vectors or not wanted:
        return None
    span = max(1, round(seconds / WINDOW))
    best = None
    best_score = -1.0
    for first in range(0, len(rows) - span + 1):
        total = 0.0
        for index in range(first, first + span):
            score = embeddings.cosine(wanted[0], vectors[index])
            total += score if usable(rows[index]["descricao"]) else score - 0.5
        if total / span > best_score:
            best_score = total / span
            best = rows[first]["inicio"]
    if best is None:
        return None
    return round(min(best, max(0.0, duration - seconds - 1.0)), 2)
