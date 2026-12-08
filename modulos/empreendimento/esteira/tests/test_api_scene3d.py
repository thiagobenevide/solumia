import json

from esteira.web import api_scene3d
from esteira.web.app import app
from fastapi.testclient import TestClient


def make_scene(root):
    folder = root / "astronaut-on-the-moon"
    folder.mkdir(parents=True)
    scene = {
        "title": "Astronaut on the Moon",
        "duration": 15,
        "objects": [{"id": "astro", "kind": "astronaut"}, {"id": "rock", "kind": "asset"}],
        "shots": [
            {"beat": "walks", "subject": "astro", "framing": "wide", "actions": [{"kind": "walk"}]}
        ],
        "actions": [{"kind": "walk"}],
        "claims": [{"text": "x", "fact": 0}],
        "must_show": ["astro"],
    }
    (folder / "scene.json").write_text(json.dumps(scene))
    (folder / "check_01.png").write_bytes(b"png")
    return folder


def test_lists_scenes_with_their_blender_stages(tmp_path, monkeypatch):
    monkeypatch.setattr(api_scene3d, "OUTPUT", tmp_path)
    make_scene(tmp_path)
    client = TestClient(app, base_url="http://localhost")
    listed = client.get("/api/v1/scene3d").json()
    assert listed[0]["title"] == "Astronaut on the Moon" and listed[0]["checks"] == 1
    states = {}
    for item in listed[0]["stages"]:
        states[item["id"]] = item["status"]
    assert (
        states["storyboard"] == "ok" and states["check"] == "ok" and states["render"] == "pending"
    )
    detail = client.get("/api/v1/scene3d/astronaut-on-the-moon").json()
    assert detail["shot_list"][0]["actions"] == ["walk"] and detail["check_files"] == [
        "check_01.png"
    ]
    assert client.get("/api/v1/scene3d/astronaut-on-the-moon/files/check_01.png").content == b"png"
    assert (
        client.get("/api/v1/scene3d/astronaut-on-the-moon/files/scene.json.bak").status_code == 404
    )
    assert client.get("/api/v1/scene3d/missing").status_code == 404


def test_live_shows_the_partial_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(api_scene3d.trace, "DIR", tmp_path)
    state = {
        "pid": 7,
        "node": "scene3d",
        "detail": "storyboard",
        "call": {
            "name": "scene3d",
            "partial": '{"title": "Moo',
            "tokens": 4,
            "params": {"schema_name": "Storyboard"},
        },
    }
    (tmp_path / "7.json").write_text(json.dumps(state))
    (tmp_path / "8.json").write_text(json.dumps({"pid": 8, "node": "clean"}))
    client = TestClient(app, base_url="http://localhost")
    listed = client.get("/api/v1/scene3d/live").json()
    assert len(listed) == 1 and listed[0]["call"]["schema"] == "Storyboard"
    assert listed[0]["call"]["partial"].startswith('{"title"')
