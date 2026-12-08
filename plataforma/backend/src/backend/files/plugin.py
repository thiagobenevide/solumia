"""Files screen as an official plugin: the library stays in the core (Studies and the rewrite
depend on it); the plugin only turns the screen on or off in the store."""

from shared.plugins import Host, Plugin


def setup(_host: Host) -> None:
    return None


PLUGIN = Plugin(id="solumia.arquivos", name="Arquivos", setup=setup)
