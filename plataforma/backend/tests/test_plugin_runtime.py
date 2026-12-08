"""Out-of-process plugins: manifest, permissions, and a plugin outside the repository (the SDK
template) serving a route that calls llm.chat through the Platform API."""

import shutil
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from conftest import AUTH_HEADERS, CLIENT_API_KEY

from backend.core.config import Settings
from backend.main import create_app
from backend.plugin_runtime import ManifestInvalid, allows, free_port, read_manifest, supports

TEMPLATE = Path(__file__).resolve().parents[3] / "sdk" / "templates" / "community-python"
PLUGIN_ID = "author.my-plugin"


def _manifest(tmp_path: Path, text: str) -> Path:
    (tmp_path / "plugin.toml").write_text(text)
    return tmp_path


def test_manifest_rejects_official_prefix_and_bad_api(tmp_path: Path) -> None:
    base = 'name = "x"\n[backend]\ncommand = ["true"]\n'
    with pytest.raises(ManifestInvalid):
        read_manifest(_manifest(tmp_path, 'id = "solumia.x"\nplatform_api = ">=1"\n' + base))
    with pytest.raises(ManifestInvalid):
        read_manifest(_manifest(tmp_path, 'id = "a.b"\nplatform_api = ">=2"\n' + base))
    with pytest.raises(ManifestInvalid):
        text = 'id = "a.b"\nplatform_api = ">=1"\npermissions = ["root"]\n' + base
        read_manifest(_manifest(tmp_path, text))
    manifest = read_manifest(TEMPLATE)
    assert manifest.id == PLUGIN_ID
    assert manifest.api_prefix == "/api/p/author.my-plugin"


def test_platform_api_ranges() -> None:
    assert supports(">=1,<2", 1)
    assert not supports(">=2", 1)
    assert not supports("", 1)


def test_permissions_are_scoped() -> None:
    granted = ("notes.read:Saude/", "events.publish:health.*", "llm.chat")
    assert allows(granted, "notes.read", "Saude/Treinos/")
    assert not allows(granted, "notes.read", "Financas/")
    assert allows(granted, "events.publish", "health.sleep")
    assert not allows(granted, "events.publish", "finance.x")
    assert allows(granted, "llm.chat")
    assert not allows(granted, "storage")


class _FakeHost:
    def __init__(self) -> None:
        self.asked: list[Any] = []

    def chat(self, origin: str, **_: Any) -> Any:
        return _FakeChat(self, origin).send


class _FakeChat:
    def __init__(self, host: _FakeHost, origin: str) -> None:
        self.host = host
        self.origin = origin

    async def send(self, messages: list[dict[str, Any]]) -> str:
        self.host.asked.append((self.origin, messages))
        return "Olá, Ana!"


def _serve(settings: Settings, host: _FakeHost) -> tuple[uvicorn.Server, threading.Thread, Any]:
    app = create_app(settings=settings)
    app.state.plugin_runtime.host = host
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=settings.port, log_config=None)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    return server, thread, app


def _get_when_up(url: str, headers: dict[str, str]) -> httpx.Response:
    deadline = time.monotonic() + 20
    answer = httpx.get(url, headers=headers, timeout=10)
    while answer.status_code in (404, 502) and time.monotonic() < deadline:
        time.sleep(0.2)
        answer = httpx.get(url, headers=headers, timeout=10)
    return answer


def test_plugin_outside_the_repo_serves_a_route_and_calls_llm(tmp_path: Path) -> None:
    if shutil.which("python3") is None:
        pytest.skip("python3 fora do PATH")
    plugins_dir = tmp_path / "plugins"
    shutil.copytree(TEMPLATE, plugins_dir / "installed" / PLUGIN_ID)
    (plugins_dir / "enabled.json").write_text(f'["{PLUGIN_ID}"]')
    settings = Settings(
        environment="development",
        log_format="console",
        client_api_keys=CLIENT_API_KEY,
        port=free_port(),
        plugins_dir=str(plugins_dir),
    )
    host = _FakeHost()
    server, thread, app = _serve(settings, host)
    base = f"http://127.0.0.1:{settings.port}"
    try:
        answer = _get_when_up(f"{base}/api/p/{PLUGIN_ID}/hello?name=Ana", AUTH_HEADERS)
        assert answer.status_code == 200, answer.text
        assert answer.json() == {"answer": "Olá, Ana!", "count": "1"}
        assert host.asked[0][0] == "Plugin My plugin"
        # storage lives in the plugin's own data dir
        assert (plugins_dir / "data" / PLUGIN_ID / "kv" / "count.json").read_text() == "1"
        # declarative UI: the app draws this tree without new code
        screen = httpx.get(f"{base}/api/p/{PLUGIN_ID}/ui/greet?name=Ana", headers=AUTH_HEADERS)
        assert screen.json()["ui"]["filhos"][-1]["filhos"][0]["texto"] == "Olá, Ana!"
        # the app needs its key; the plugin's token is not a client key
        assert httpx.get(f"{base}/api/p/{PLUGIN_ID}/hello").status_code == 401
        token = app.state.plugin_runtime.plugins[PLUGIN_ID].token
        plugin_headers = {"Authorization": f"Bearer {token}"}
        assert httpx.get(f"{base}/api/notas", headers=plugin_headers).status_code == 401
        # only the permissions of the manifest
        denied = httpx.post(
            f"{base}/plugin-api/v1/notes", json={"titulo": "x"}, headers=plugin_headers
        )
        assert denied.status_code == 403
        assert httpx.get(f"{base}/plugin-api/v1/me").status_code == 401
    finally:
        server.should_exit = True
        thread.join(15)
