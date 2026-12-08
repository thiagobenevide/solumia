"""YouTube channels (Empreendimento) as a platform plugin, at `/api/youtube`."""

from shared.plugins import Host, Plugin, Route
from youtube.api import router
from youtube.channels import Youtube
from youtube.schema import KINDS_NOTE


def setup(host: Host) -> None:
    host.state.youtube = Youtube(host.state.cofre, host.settings.youtube_vault)
    host.provide("note_types", KINDS_NOTE)


PLUGIN = Plugin(
    id="solumia.empreendimento",
    name="Empreendimento",
    setup=setup,
    routes=(Route(router, "/api/youtube"),),
)
