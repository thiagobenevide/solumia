import pytest

from panel import pc_worker as pc


@pytest.fixture
def lancados(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    done: list[tuple[str, ...]] = []
    monkeypatch.setattr(pc, "_post", lambda *a: done.append(a))
    monkeypatch.setattr(pc.shutil, "which", lambda exe: f"/usr/bin/{exe}")
    return done


async def test_opens_site_and_searches(lancados: list[tuple[str, ...]]) -> None:
    await pc.execute({"acao": "abrir_site", "url": "youtube.com/@ThiagoBenevide"})
    await pc.execute({"acao": "pesquisar", "consulta": "Flamengo hoje", "onde": "youtube"})
    assert lancados == [
        ("brave-browser", "https://youtube.com/@ThiagoBenevide"),
        ("brave-browser", "https://www.youtube.com/results?search_query=Flamengo+hoje"),
    ]


async def test_refuses_outside_list(lancados: list[tuple[str, ...]]) -> None:
    for request in (
        {"acao": "shell", "comando": "rm -rf ~"},
        {"acao": "abrir_programa", "nome": "bash"},
        {"acao": "abrir_site", "url": "file:///etc/passwd"},
    ):
        with pytest.raises(pc.CommandInvalid):
            await pc.execute(request)
    assert lancados == []
