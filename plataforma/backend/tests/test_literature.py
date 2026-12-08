import time
from pathlib import Path
from typing import Any

import pytest
from conftest import AUTH_HEADERS, CLIENT_API_KEY
from fastapi.testclient import TestClient
from test_files import PDF

from backend.core.config import Settings
from backend.main import create_app


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    s = Settings(
        client_api_keys=CLIENT_API_KEY, arquivos_dir=str(tmp_path / "arquivos"),
        notas_dir=str(tmp_path / "notas"), estudos_dir=str(tmp_path / "estudos"),
    )
    return TestClient(create_app(settings=s), headers=AUTH_HEADERS)


def _upload(api: TestClient, nome: str) -> dict:
    r = api.post("/api/arquivos", files={"arquivo": (nome, PDF)}, data={"pasta": ""})
    assert r.status_code == 201, r.text
    return r.json()


def _items(api: TestClient) -> dict[str, dict]:
    r = api.get("/api/arquivos/literatura")
    assert r.status_code == 200, r.text
    return {i["id"]: i for i in r.json()["itens"]}


def test_shelf_lists_files_unclassified_and_person_corrects(api: TestClient) -> None:
    a = _upload(api, "paper.pdf")
    item = _items(api)[a["id"]]
    assert item["origem"] == "arquivo" and item["material"] is None
    r = api.patch(f"/api/arquivos/{a['id']}", json={"material": "artigo", "ano": 2021})
    assert r.status_code == 200, r.text
    item = _items(api)[a["id"]]
    assert item["material"] == "artigo" and item["ano"] == 2021


def test_claude_classifies_pending(api: TestClient) -> None:
    a = _upload(api, "livro.pdf")
    rewrite = api.app.state.reescrita  # type: ignore[attr-defined]

    async def fake(req: dict[str, Any]) -> dict[str, Any]:
        assert "livro" in req["prompt"]
        return {"itens": [{"id": a["id"], "material": "livro", "subtipo": "livro técnico",
                           "autores": "Kleppmann, M.", "ano": 2017, "area": "Dados",
                           "resumo": "Sistemas de dados."}]}

    rewrite.executar_json = fake
    rewrite.disponivel = lambda: ""
    # one event loop for the whole block: the background task keeps running between requests
    with api:
        r = api.post("/api/arquivos/literatura/classificar", json={})
        assert r.status_code == 202, r.text
        for _ in range(50):
            if api.get("/api/arquivos/literatura/classificar").json()["estado"] != "rodando":
                break
            time.sleep(0.05)
        item = _items(api)[a["id"]]
    assert item["material"] == "livro" and item["autores"] == "Kleppmann, M."
    assert item["resumo"] == "Sistemas de dados."
    r = api.patch(f"/api/arquivos/{a['id']}", json={"notas": "ler cap. 5"})
    assert r.status_code == 200 and _items(api)[a["id"]]["notas"] == "ler cap. 5"
