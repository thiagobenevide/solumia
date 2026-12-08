import json

from esteira import publication
from esteira.web import app as painel
from esteira.web.app import app
from fastapi.testclient import TestClient

c = TestClient(app, base_url="http://localhost")


def test_chapters_start_at_zero_and_skip_short_ones(tmp_path, monkeypatch):
    parts = [("Abertura", 3.2), ("Curta", 8.0), ("O horizonte", 135.5), ("Sem tempo", None)]
    monkeypatch.setattr(publication, "part_starts", lambda folder: parts)
    chapters = publication.chapters(tmp_path)
    assert [ch["tempo"] for ch in chapters] == ["00:00", "02:15"]
    assert chapters[1]["nome"] == "O horizonte"
    assert publication.clock(3723) == "1:02:03"


def test_tags_from_keywords_without_repeats_and_within_limit(tmp_path):
    folder = tmp_path / "cosmo-atomico" / "008"
    folder.mkdir(parents=True)
    keys = [{"texto": "Buraco negro"}, {"texto": "buraco negro"}]
    (folder / "chaves.json").write_text(json.dumps(keys))
    (folder / "roteiro.json").write_text(json.dumps({"tags": ["#astronomia"]}))
    assert publication.suggested_tags(folder) == ["Buraco negro", "astronomia", "cosmo atomico"]
    many = publication.clean_tags(["x" * 60] * 1 + [f"tag{i}" * 10 for i in range(20)])
    assert len(", ".join(many)) <= publication.TAGS_LIMIT


def test_publication_routes_save_partial_and_mark_published(tmp_path, monkeypatch):
    monkeypatch.setattr(painel, "_folder", lambda ep: tmp_path)
    r = c.put("/api/v1/episodios/canal-001/publicacao",
              json={"prazo": "2026-12-12", "playlist": "Cosmos", "tags": ["a", "A", " b "]})
    assert r.status_code == 200 and r.json()["tags"] == ["a", "b"]
    r = c.put("/api/v1/episodios/canal-001/publicacao", json={"criancas": False})
    assert r.json()["prazo"] == "2026-12-12" and r.json()["criancas"] is False
    bad = c.put("/api/v1/episodios/canal-001/publicacao", json={"prazo": "amanhã"})
    assert bad.status_code == 422
    done = c.post("/api/v1/episodios/canal-001/publicado", json={"url": "https://youtu.be/x"}).json()
    assert done["publicado_em"] and done["url"] == "https://youtu.be/x"
    assert "publicado_em" not in c.delete("/api/v1/episodios/canal-001/publicado").json()
