import json

from esteira import corrections
from esteira.corrections import Edit, Plan

SCENES = [
    {
        "id": 1,
        "inicio": 0.0,
        "fim": 10.0,
        "tipo": "video",
        "busca_en": "city",
        "texto": "Abertura.",
    },
    {
        "id": 2,
        "inicio": 140.0,
        "fim": 155.0,
        "tipo": "imagem",
        "busca_en": "bank",
        "texto": "A inflação sobe.",
    },
    {"id": 3, "inicio": 300.0, "fim": 320.0, "tipo": "video", "busca_en": "money", "texto": "Fim."},
]


class FakeProject:
    def __init__(self, folder):
        self.folder_path = folder
        self.applied = None

    def load_json(self, name):
        return {"cenas": SCENES}


def test_time_in_request_narrows_scenes():
    picked = corrections.relevant_scenes(SCENES, "troca a imagem em 2:31 por algo sobre inflação")
    assert [scene["id"] for scene in picked] == [2]
    assert corrections.relevant_scenes(SCENES, "deixa tudo mais escuro") == SCENES


def test_edits_keep_only_known_scenes_and_set_fields():
    edits = [Edit(id=2, busca_en="inflation prices"), Edit(id=9, busca_en="x"), Edit(id=3)]
    lines = corrections.to_lines(edits, {2, 3})
    assert lines == [json.dumps({"id": 2, "busca_en": "inflation prices"})]


def test_fix_applies_through_adjust_and_logs(tmp_path, monkeypatch):
    plan = Plan(edits=[Edit(id=2, busca_en="inflation prices", tipo="video")], unsupported="")
    monkeypatch.setattr(corrections.local, "ask", lambda *args, **kwargs: plan)
    monkeypatch.setattr(corrections, "LOG", tmp_path / "log.jsonl")
    applied = []

    def fake_adjust(project, file):
        with open(file) as handle:
            applied.append(handle.read())

    monkeypatch.setattr(corrections.summary, "adjust", fake_adjust)
    corrections.fix(FakeProject(tmp_path), "troca a imagem em 2:31 por inflação")
    assert '"busca_en": "inflation prices"' in applied[0]
    entry = json.loads((tmp_path / "log.jsonl").read_text())
    assert entry["request"].startswith("troca")
