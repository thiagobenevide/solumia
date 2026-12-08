"""Example as an official plugin, at `/api/example`."""

from shared.plugins import Host, Plugin, Route

from example.api import router


def setup(host: Host) -> None:
    host.state.example_llm = host.chat("Example", think=False)


PLUGIN = Plugin(
    id="solumia.example", name="Example", setup=setup, routes=(Route(router, "/api/example"),)
)
