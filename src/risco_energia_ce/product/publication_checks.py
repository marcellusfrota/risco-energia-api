"""Conferência de uma publicação de estado antes de trocar o arquivo (D-054 §5.7).

Se algo não confere, o arquivo anterior fica no lugar e a rotina sai com o código 2.
"""

from collections.abc import Iterable, Mapping, Set
from datetime import date, timedelta
from typing import Any

from risco_energia_ce.errors import PublicationError

CHANCES = ("chance_semana", "chance_mes")


def _chances(rows: Iterable[Mapping[str, Any]], where: str) -> None:
    for row in rows:
        for key in CHANCES:
            value = row.get(key)
            if value is not None and not 0 <= float(value) <= 1:
                raise PublicationError(f"{where} {row.get('codigo', '')}: {key} = {value}")


def _months(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month


def check_state_data(data: Mapping[str, Any], ibge_codes: Set[str]) -> None:
    """Levanta `PublicationError` se a publicação do estado não confere.

    Confere: cidades com e sem ficha somam a lista do IBGE, sem repetição; chances entre 0
    e 1 no estado, nos municípios e nos circuitos; período da ficha dentro de "dados até";
    meses da ficha = meses do período menos os meses fora.
    """
    if "uf" not in data:
        raise PublicationError("Publicação sem `uf`.")
    with_sheet = [str(m["codigo"]) for m in data["municipios"]]
    without = [str(m["codigo"]) for m in data["sem_ficha"]]
    everyone = with_sheet + without
    if len(everyone) != len(set(everyone)):
        raise PublicationError("Município repetido entre as fichas e as cidades sem ficha.")
    if set(everyone) != set(ibge_codes):
        missing = sorted(set(ibge_codes) - set(everyone))[:5]
        extra = sorted(set(everyone) - set(ibge_codes))[:5]
        raise PublicationError(
            f"Cidades com e sem ficha não somam a lista do IBGE ({len(everyone)} de "
            f"{len(ibge_codes)}); faltam {missing}, sobram {extra}."
        )
    _chances([data["estado"]], "estado")
    _chances(data["municipios"], "município")
    for m in data["municipios"]:
        _chances(m["lista_circuitos"], f"circuito de {m['codigo']}:")
    ficha = data["ficha"]
    start = date.fromisoformat(ficha["inicio"])
    end = date.fromisoformat(ficha["fim_exclusivo"])
    until = date.fromisoformat(data["previsao"]["dados_ate"])
    if not start < end <= until + timedelta(days=1):
        raise PublicationError(
            f"Período da ficha [{start}, {end}) incoerente com dados até {until}."
        )
    expected = _months(start, end) - len(ficha["meses_fora"])
    if ficha["meses"] != expected:
        raise PublicationError(f"Ficha com {ficha['meses']} meses; o período dá {expected}.")
