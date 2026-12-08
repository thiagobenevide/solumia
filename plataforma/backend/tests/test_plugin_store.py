"""Plugins module (store): official plugins removed and reinstalled, community install with
permission consent, safe archive extraction."""

import io
import json
import shutil
import tarfile
from pathlib import Path

import pytest
from conftest import AUTH_HEADERS, CLIENT_API_KEY
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app
from backend.plugin_store import InstallError, _extract

TEMPLATE = Path(__file__).resolve().parents[3] / "sdk" / "templates" / "community-python"
PLUGIN_ID = "author.my-plugin"


@pytest.fixture
def store_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        environment="development",
        log_format="console",
        client_api_keys=CLIENT_API_KEY,
        plugins_dir=str(tmp_path / "plugins"),
        rotinas_dir=str(tmp_path / "rotinas"),
    )
    return TestClient(create_app(settings=settings), headers=AUTH_HEADERS)


def _official(listing: dict, plugin_id: str) -> dict:
    for item in listing["oficiais"]:
        if item["id"] == plugin_id:
            return item
    raise AssertionError(plugin_id)


def test_official_plugin_is_removed_and_reinstalled(store_client: TestClient) -> None:
    assert store_client.get("/api/rotinas/tarefas").status_code == 200
    listing = store_client.delete("/api/plugins/solumia.rotinas").json()
    assert _official(listing, "solumia.rotinas")["ligado"] is False
    assert store_client.get("/api/rotinas/tarefas").status_code == 404
    listing = store_client.post("/api/plugins/solumia.rotinas/ligar", json={}).json()
    assert _official(listing, "solumia.rotinas")["ligado"] is True
    assert store_client.get("/api/rotinas/tarefas").status_code == 200


def test_clean_install_starts_without_official_plugins(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "plugins"
    plugins_dir.mkdir()
    (plugins_dir / "official.json").write_text("[]")
    settings = Settings(
        environment="development",
        log_format="console",
        client_api_keys=CLIENT_API_KEY,
        plugins_dir=str(plugins_dir),
    )
    client = TestClient(create_app(settings=settings), headers=AUTH_HEADERS)
    for item in client.get("/api/plugins").json()["oficiais"]:
        assert item["ligado"] is False
    assert client.get("/api/rotinas/tarefas").status_code == 404


def test_community_install_needs_permission_consent(
    store_client: TestClient, tmp_path: Path
) -> None:
    folder = tmp_path / "src"
    shutil.copytree(TEMPLATE, folder)
    r = store_client.post("/api/plugins/instalar", json={"origem": str(folder)})
    assert r.status_code == 200, r.text
    assert r.json()["permissoes"] == ["llm.chat", "storage"]
    listing = store_client.get("/api/plugins").json()
    assert listing["comunidade"][0]["ligado"] is False
    denied = store_client.post(
        f"/api/plugins/{PLUGIN_ID}/ligar", json={"permissoes_aceitas": ["llm.chat"]}
    )
    assert denied.status_code == 422
    lock = json.loads((tmp_path / "plugins" / "plugins.lock").read_text())
    assert lock[PLUGIN_ID]["versao"] == "0.1.0"
    assert len(lock[PLUGIN_ID]["sha256"]) == 64
    removed = store_client.delete(f"/api/plugins/{PLUGIN_ID}").json()
    assert removed["comunidade"] == []


def test_url_install_requires_checksum(store_client: TestClient) -> None:
    r = store_client.post("/api/plugins/instalar", json={"origem": "https://example.com/p.zip"})
    assert r.status_code == 422
    assert "SHA-256" in r.json()["error"]["message"]


def _tar(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def test_archive_paths_outside_the_folder_are_refused(tmp_path: Path) -> None:
    with pytest.raises(InstallError):
        _extract(_tar({"../evil.py": b"x"}), tmp_path)


def test_archive_with_single_top_folder(tmp_path: Path) -> None:
    data = _tar({"p-1.0/plugin.toml": b'id = "a.b"'})
    assert _extract(data, tmp_path).name == "p-1.0"


def test_install_from_url_checks_sha256(store_client: TestClient, tmp_path: Path) -> None:
    import hashlib
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    published = tmp_path / "site"
    published.mkdir()
    archive = published / "p.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(TEMPLATE, arcname="author.my-plugin-0.1.0")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    handler = partial(SimpleHTTPRequestHandler, directory=str(published))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/p.tar.gz"
    try:
        wrong = store_client.post("/api/plugins/instalar", json={"origem": url, "sha256": "0" * 64})
        assert wrong.status_code == 422
        ok = store_client.post("/api/plugins/instalar", json={"origem": url, "sha256": digest})
        assert ok.status_code == 200, ok.text
        assert ok.json()["id"] == PLUGIN_ID
    finally:
        server.shutdown()


def test_index_with_key_requires_a_valid_ed25519_signature(
    store_client: TestClient, tmp_path: Path
) -> None:
    import base64
    import hashlib
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.generate()
    other = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    published = tmp_path / "site"
    published.mkdir()
    archive = published / "p.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(TEMPLATE, arcname="author.my-plugin-0.1.0")
    data = archive.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    good = base64.b64encode(key.sign(data)).decode()
    forged = base64.b64encode(other.sign(data)).decode()
    bad_key = store_client.post(
        "/api/plugins/indices", json={"nome": "x", "url": "https://e.com/i", "chave": "abc"}
    )
    assert bad_key.status_code == 422
    added = store_client.post(
        "/api/plugins/indices",
        json={
            "nome": "assinado",
            "url": "https://e.com/i.json",
            "chave": base64.b64encode(public).decode(),
        },
    )
    assert added.status_code == 200, added.text
    handler = partial(SimpleHTTPRequestHandler, directory=str(published))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/p.tar.gz"
    body = {"origem": url, "sha256": digest, "indice": "assinado"}
    try:
        unsigned = store_client.post("/api/plugins/instalar", json=body)
        assert unsigned.status_code == 422
        assert "assinado" in unsigned.json()["error"]["message"]
        wrong = store_client.post("/api/plugins/instalar", json={**body, "assinatura": forged})
        assert wrong.status_code == 422
        ok = store_client.post("/api/plugins/instalar", json={**body, "assinatura": good})
        assert ok.status_code == 200, ok.text
        lock = json.loads((tmp_path / "plugins" / "plugins.lock").read_text())
        assert lock[PLUGIN_ID]["assinado"] is True
        assert lock[PLUGIN_ID]["indice"] == "assinado"
        folder = {"origem": str(TEMPLATE), "indice": "assinado"}
        assert store_client.post("/api/plugins/instalar", json=folder).status_code == 422
    finally:
        server.shutdown()
