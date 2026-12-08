"""Finances as a platform plugin, at `/api/financas`."""

from datetime import date

from finance.api import router
from finance.warehouse import Warehouse
from shared.plugins import Host, Plugin, Route


def setup(host: Host) -> None:
    warehouse = Warehouse(host.settings.financas_dir)
    host.state.financas = warehouse
    host.state.financas_llms = {
        "local": host.chat("Finanças", timeout=600),
        # long JSON answers checked by code (impact map): no reasoning, which alone took minutes
        "local_direto": host.chat("Finanças", 600, think=False),
        # scenarios conversation (text/voice): no reasoning, to answer in seconds
        "local_rapido": host.chat("Finanças", think=False),
    }
    host.provide("period_data", PeriodData(warehouse).lines)


class PeriodData:
    """Spending per day in the period, for the health analysis."""

    def __init__(self, warehouse: Warehouse) -> None:
        self.warehouse = warehouse

    def lines(self, start: date, end: date) -> list[str]:
        d1 = start.isoformat()
        d2 = end.isoformat()
        spending: dict[str, float] = {}
        for t in self.warehouse.todos("transacoes"):
            day = str(t.get("data") or "")[:10]
            if d1 <= day <= d2 and (t.get("valor") or 0) < 0:
                spending[day] = spending.get(day, 0) - t["valor"]
        if not spending:
            return []
        lines = ["## Gastos por dia (R$)"]
        for day, value in sorted(spending.items()):
            lines.append(f"- {day}: {value:.2f}")
        return lines


PLUGIN = Plugin(
    id="solumia.financas",
    name="Finanças",
    setup=setup,
    routes=(Route(router, "/api/financas"),),
)
