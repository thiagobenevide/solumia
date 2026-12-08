"""YouTube publication data of one episode: `<ep>/publicacao.json` (deadline, tags, playlist,
category, audience, schedule, when it was published) plus the deterministic kit parts the app
copies — chapters with times and suggested tags. No LLM: chapters come from the script's
"## Parte" titles and the narration times; tags from the episode keywords (`chaves.json`),
the script and the channel.
"""
import json
from datetime import date, datetime

from pydantic import BaseModel, Field

FILE = "publicacao.json"
TAGS_LIMIT = 500  # YouTube: characters of all tags together
CHAPTER_MIN_SECONDS = 10  # YouTube ignores the chapter list when one is shorter than this


class Settings(BaseModel):
    """Partial update of `publicacao.json` (`PUT /episodios/{ep}/publicacao`): only sent fields
    change."""
    prazo: date | None = None
    playlist: str | None = Field(None, max_length=150)
    categoria: str | None = Field(None, max_length=80)
    criancas: bool | None = None  # made for kids
    agendamento: datetime | None = None
    tags: list[str] | None = Field(None, max_length=60)


def load(folder):
    path = folder / FILE
    try:
        return json.loads(path.read_text()) if path.exists() else {}
    except ValueError:
        return {}


def save(folder, data):
    (folder / FILE).write_text(json.dumps(data, ensure_ascii=False, indent=1))
    return data


def update(folder, settings):
    data = load(folder)
    for key, value in settings.model_dump(mode="json", exclude_unset=True).items():
        if key == "tags" and value is not None:
            value = clean_tags(value)
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    return save(folder, data)


def mark_published(folder, url=""):
    data = load(folder)
    data["publicado_em"] = datetime.now().isoformat(timespec="seconds")
    if url:
        data["url"] = url
    return save(folder, data)


def unmark_published(folder):
    data = load(folder)
    data.pop("publicado_em", None)
    data.pop("url", None)
    return save(folder, data)


def clock(seconds):
    """00:00 / 1:02:03, as YouTube reads chapter times."""
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def part_starts(folder):
    """[(name, seconds or None)] of each script part, by the first timed sentence of its opening
    speech (same rule as the chapter graphics in `graphics/plan.py`)."""
    from esteira.graphics.plan import _speech_to_sentence
    from esteira.project import Project
    rot_file = folder / "roteiro.json"
    if not rot_file.exists():
        return []
    rot = json.loads(rot_file.read_text())
    chapters = rot.get("capitulos", [])
    project = Project(folder)
    if not chapters or not project.path_of("frases.json").exists():
        return [(cap.get("nome", ""), None) for cap in chapters]
    sentences = project.load_json("frases.json")
    mapping = _speech_to_sentence(project.script_path().read_text())
    output = []
    for cap in chapters:
        start = mapping[min(cap["fala"], len(mapping) - 1)] if mapping else 0
        found = None
        for i in range(start, len(sentences)):
            if sentences[i]["ini"] is not None:
                found = sentences[i]["ini"]
                break
        output.append((cap.get("nome", ""), found))
    return output


def chapters(folder):
    """[{tempo, segundos, nome}] for the description: first always 00:00, increasing times, none
    shorter than 10 s. Parts without a time (narration not aligned yet) are left out."""
    output = []
    for name, seconds in part_starts(folder):
        if seconds is None or not name:
            continue
        if not output:
            seconds = 0.0
        elif seconds - output[-1]["segundos"] < CHAPTER_MIN_SECONDS:
            continue
        output.append({"tempo": clock(seconds), "segundos": round(seconds, 2), "nome": name})
    return output


def clean_tags(tags):
    """Trimmed, without repeats (case-insensitive) and within 500 characters joined by commas."""
    output, seen, used = [], set(), 0
    for tag in tags:
        text = str(tag).strip().strip("#").strip()
        key = text.lower()
        if not text or key in seen:
            continue
        cost = len(text) + (2 if output else 0)
        if used + cost > TAGS_LIMIT:
            break
        seen.add(key)
        output.append(text)
        used += cost
    return output


def suggested_tags(folder):
    """Episode keywords (`chaves.json`, the words that pop on screen), script tags and the
    channel."""
    raw = []
    keys = folder / "chaves.json"
    if keys.exists():
        try:
            for item in json.loads(keys.read_text()):
                raw.append(item.get("texto", ""))
        except (ValueError, AttributeError):
            pass
    rot_file = folder / "roteiro.json"
    if rot_file.exists():
        try:
            for tag in json.loads(rot_file.read_text()).get("tags", []):
                raw.append(tag)
        except ValueError:
            pass
    raw.append(folder.parent.name.replace("-", " "))
    return clean_tags(raw)
