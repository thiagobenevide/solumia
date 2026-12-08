"""Template plugin: the app calls GET /api/p/author.my-plugin/hello?name=Ana."""

from solumia_sdk import Plugin, Request

plugin = Plugin()


@plugin.get("/hello")
def hello(request: Request) -> dict[str, str]:
    name = request.query.get("name", "world")
    count = (plugin.api.get("count") or 0) + 1
    plugin.api.put("count", count)
    answer = plugin.api.chat([{"role": "user", "content": f"Greet {name} in one sentence."}])
    return {"answer": answer, "count": str(count)}


@plugin.get("/ui")
def screen(request: Request) -> dict[str, object]:
    """Declarative UI: the app draws this tree (no Dart code is downloaded)."""
    return {"ui": _screen("")}


@plugin.get("/ui/greet")
def greet(request: Request) -> dict[str, object]:
    answer = hello(request)
    return {"ui": _screen(answer["answer"]), "mensagem": f"Greeting #{answer['count']}"}


def _screen(answer: str) -> dict[str, object]:
    children: list[dict[str, object]] = [
        {"tipo": "titulo", "texto": "My plugin"},
        {"tipo": "campo", "nome": "name", "rotulo": "Name"},
        {
            "tipo": "botao",
            "rotulo": "Greet",
            "acao": {"metodo": "GET", "caminho": "/ui/greet", "enviar": ["name"]},
        },
    ]
    if answer:
        children.append({"tipo": "cartao", "filhos": [{"tipo": "texto", "texto": answer}]})
    return {"tipo": "coluna", "filhos": children}


if __name__ == "__main__":
    plugin.run()
