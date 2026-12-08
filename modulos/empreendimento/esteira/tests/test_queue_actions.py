import json
import time

from esteira.web import api_system, queue
from esteira.web.app import app
from fastapi.testclient import TestClient


def write_queue(path, tasks):
    path.write_text(json.dumps(tasks))


def task(tid, state, slot="machine", ep="finlumia-004", command="scenes", args=()):
    return {
        "id": tid,
        "ep": ep,
        "comando": command,
        "args": list(args),
        "vaga": slot,
        "estado": state,
    }


def test_prioritize_moves_to_the_front_of_its_slot(tmp_path, monkeypatch):
    monkeypatch.setattr(queue, "FILE", tmp_path / "fila.json")
    write_queue(
        queue.FILE,
        [
            task(1, "rodando"),
            task(2, "na fila"),
            task(3, "na fila", slot="claude"),
            task(4, "na fila", ep="finlumia-005"),
        ],
    )
    client = TestClient(app, base_url="http://localhost")
    assert client.post("/api/v1/fila/4/priorizar").status_code == 200
    order = []
    for t in json.loads(queue.FILE.read_text()):
        order.append(t["id"])
    assert order == [1, 4, 2, 3]
    assert client.post("/api/v1/fila/1/priorizar").status_code == 409


def test_retry_requeues_the_same_command(tmp_path, monkeypatch):
    monkeypatch.setattr(queue, "FILE", tmp_path / "fila.json")
    monkeypatch.setattr(
        queue.locks, "slot", lambda command, engine: "claude" if engine == "claude" else "machine"
    )
    write_queue(
        queue.FILE,
        [
            task(1, "erro", slot="claude", command="curate", args=["--engine", "claude"]),
            task(2, "rodando"),
        ],
    )
    client = TestClient(app, base_url="http://localhost")
    again = client.post("/api/v1/fila/1/repetir").json()
    assert (
        again["comando"] == "curate"
        and again["args"] == ["--engine", "claude"]
        and again["estado"] == "na fila"
    )
    assert client.post("/api/v1/fila/1/repetir").status_code == 409  # already queued again
    assert client.post("/api/v1/fila/2/repetir").status_code == 409  # still running


def test_local_usage_splits_local_and_claude(tmp_path):
    now = time.time()
    log = tmp_path / "trace.jsonl"
    lines = [
        {
            "kind": "call",
            "engine": "local",
            "name": "scene3d",
            "seconds": 3600,
            "t": now,
            "input_tokens": 100,
            "output_tokens": 50,
        },
        {"kind": "call", "engine": "claude", "name": "fabrica_peca", "seconds": 20, "t": now},
        {"kind": "node", "t": now},
    ]
    log.write_text("\n".join(json.dumps(item) for item in lines) + "\n")
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    claude = [{"t": today + "T10:00:00", "reason": "fabrica_peca", "cost": 1.0}]
    usage = api_system.local_usage(log, claude, 1000, 1.0, 5.0, today)
    assert usage["chamadas"] == 1 and usage["chamadas_claude"] == 1 and usage["pct_local"] == 50
    assert usage["tokens"] == 150 and usage["energia_brl"] == 1.0  # 1 kW for 1 h at R$ 1/kWh
    last = usage["por_dia"][-1]
    assert last["dia"] == today and last["local_brl"] == 1.0 and last["claude_brl"] == 5.0
    stages = {}
    for entry in usage["por_etapa"]:
        stages[entry["etapa"]] = entry
    assert stages["scene3d"]["local_brl"] == 1.0 and stages["fabrica_peca"]["claude_brl"] == 5.0
