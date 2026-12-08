import json

from esteira.web import api_research
from esteira.web.app import app
from fastapi.testclient import TestClient


def test_lists_and_reads_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(api_research, "CACHE", tmp_path)
    (tmp_path / "policy").mkdir()
    (tmp_path / "policy" / "finlumia-004.json").write_text(
        json.dumps({"name": "finlumia-004", "summary": {"high": 0}, "text": []}))
    (tmp_path / "policy" / "finlumia-004.md").write_text("# Policy check")
    client = TestClient(app, base_url="http://localhost")
    listed = client.get("/api/v1/research/policy").json()
    assert listed[0]["name"] == "finlumia-004" and listed[0]["summary"] == {"high": 0}
    assert client.get("/api/v1/research/policy/finlumia-004").json()["text"] == []
    assert client.get("/api/v1/research/policy/finlumia-004/text").text == "# Policy check"
    assert client.get("/api/v1/research/other").status_code == 404
    assert client.get("/api/v1/research/policy/..").status_code in (400, 404)


def test_funnel_follows_the_episode(tmp_path, monkeypatch):
    folder = tmp_path / "ep"
    folder.mkdir()
    origin = "/vault/Roteiro — 004 X.md"
    (folder / "roteiro.json").write_text(
        json.dumps({"canal": "finlumia", "titulo": "X", "origem": origin, "fontes": ["a", "b"]}))
    (tmp_path / "factcheck").mkdir()
    (tmp_path / "factcheck" / "Roteiro — 004 X.json").write_text(json.dumps({"blocking": 2}))
    (tmp_path / "policy").mkdir()
    (tmp_path / "policy" / "finlumia-004.json").write_text(json.dumps({"summary": {"low": 3}}))
    stages = {"clean": {"status": "ok"}, "scenes": {"status": "running"}}
    monkeypatch.setattr(api_research.status, "stages", lambda f: stages)
    steps = api_research.funnel_steps("finlumia-004", folder, tmp_path, False)
    states = {}
    for item in steps:
        states[item["id"]] = item["status"]
    assert states == {"demand": "pending", "ideas": "pending", "research": "ok", "script": "ok",
                      "factcheck": "warn", "policy": "ok", "production": "running",
                      "final": "pending"}
