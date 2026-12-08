"""Electronics as a platform plugin: circuit CAD and SPICE simulation at `/api/eletronica`."""

import shutil
from typing import Any

from electronics.api import router
from electronics.api_simulation import router as simulation_router
from electronics.libraries import Libraries
from electronics.projects import Projects
from electronics.simulation import Simulations
from shared.ngspice import run_ngspice
from shared.plugins import Host, Plugin, Route


def setup(host: Host) -> None:
    settings = host.settings
    state = host.state
    state.bibliotecas_eletronica = Libraries(settings.eletronica_dir)
    state.projetos_eletronica = Projects(
        settings.eletronica_dir, state.bibliotecas_eletronica.obter
    )
    state.eletronica_kicad_versao = settings.eletronica_kicad_versao
    spice = Spice(host)
    state.simulacoes_eletronica = Simulations(spice.run, spice.available)


class Spice:
    """SPICE simulation as a worker task (`simular_spice`); without a worker, ngspice on the
    backend."""

    def __init__(self, host: Host) -> None:
        self.host = host
        self.timeout = host.settings.eletronica_simulacao_timeout_s
        self.binary = host.settings.eletronica_ngspice_bin

    def available(self) -> str | None:
        if not self.host.worker_connected() and shutil.which(self.binary) is None:
            return (
                "Nenhum worker conectado e o ngspice não está instalado no servidor. "
                "Ligue o Worker no PC (com o ngspice) ou instale o ngspice."
            )
        return None

    async def run(self, netlist: str) -> dict[str, Any]:
        if not self.host.worker_connected():
            return await run_ngspice(netlist, self.timeout, self.binary)
        payload = {"netlist": netlist, "timeout_s": self.timeout}
        return await self.host.worker_task(
            "simular_spice", payload, self.timeout + 15, "Eletrônica (simulação)"
        )


PLUGIN = Plugin(
    id="solumia.eletronica",
    name="Eletrônica",
    setup=setup,
    routes=(Route(router, "/api/eletronica"), Route(simulation_router, "/api/eletronica")),
)
