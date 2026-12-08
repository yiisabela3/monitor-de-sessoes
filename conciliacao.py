from dataclasses import dataclass
from typing import NamedTuple

from banco import PASTA_DADOS, ler_eventos


CSV_MONITOR_DEMO = PASTA_DADOS / "eventos_monitor_demo.csv"


class Evento(NamedTuple):
    horario: str
    acao: str
    maquina: str
    sessao: str
    usuario: str


@dataclass(frozen=True)
class ComparacaoLogs:
    em_ambos: int
    so_na_origem: tuple[Evento, ...]
    so_no_monitor: tuple[Evento, ...]


def comparar_logs(caminho_origem, caminho_monitor):
    """Compara os eventos únicos depois de normalizar os horários em UTC."""
    conjuntos = []
    for caminho in (caminho_origem, caminho_monitor):
        try:
            conjuntos.append({Evento(*evento) for evento in ler_eventos(caminho)})
        except ValueError as erro:
            raise ValueError(f"{caminho.name}: {erro}") from erro

    origem, monitor = conjuntos
    return ComparacaoLogs(
        em_ambos=len(origem & monitor),
        so_na_origem=tuple(sorted(origem - monitor, reverse=True)),
        so_no_monitor=tuple(sorted(monitor - origem, reverse=True)),
    )
