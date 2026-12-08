"""Plugin host: the first-party modules are discovered through entry points (needs `uv sync`)."""

from fastapi.testclient import TestClient

from shared.plugins import Plugin, in_order

FIRST_PARTY = {
    "solumia.codigo": "/api/codigo",
    "solumia.concursos": "/api/concursos",
    "solumia.design": "/api/design",
    "solumia.eletronica": "/api/eletronica",
    "solumia.estudos": "/api/estudos",
    "solumia.financas": "/api/financas",
    "solumia.painel": "/api/painel",
    "solumia.rotinas": "/api/rotinas",
    "solumia.saude": "/api/saude",
    "solumia.empreendimento": "/api/youtube",
}


def test_first_party_plugins_are_loaded_and_mounted(client: TestClient) -> None:
    app = client.app
    loaded = set()
    for plugin in app.state.plugins:  # type: ignore[attr-defined]
        loaded.add(plugin.id)
    assert set(FIRST_PARTY) <= loaded
    paths = set(app.openapi()["paths"])  # type: ignore[attr-defined]
    for prefix in FIRST_PARTY.values():
        found = False
        for path in paths:
            if path.startswith(prefix):
                found = True
        assert found, prefix


def test_panel_receives_actions_of_other_plugins(client: TestClient) -> None:
    modules = client.app.state.painel_fontes.modulos  # type: ignore[attr-defined]
    assert {"criar_caderno", "criar_fluxograma", "criar_leitura"} <= set(modules)


def test_routes_require_the_client_key(client: TestClient) -> None:
    assert client.get("/api/rotinas/tarefas").status_code == 401


def _noop(_host: object) -> None:
    return None


def test_setup_order_follows_requires() -> None:
    a = Plugin(id="a", name="A", setup=_noop, requires=("b",))
    b = Plugin(id="b", name="B", setup=_noop)
    ordered = []
    for plugin in in_order([a, b]):
        ordered.append(plugin.id)
    assert ordered == ["b", "a"]
