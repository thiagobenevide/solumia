"""Notes screen as an official plugin: the vault service stays in the core (the Platform API and
other plugins depend on it); the plugin only turns the screen on or off in the store."""

from shared.plugins import Host, Plugin


def setup(_host: Host) -> None:
    return None


PLUGIN = Plugin(id="solumia.notas", name="Notas", setup=setup)
