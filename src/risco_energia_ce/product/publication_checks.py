"""Conferência de uma publicação de estado antes de trocar o arquivo (D-054 §5.7).

Se algo não confere, o arquivo anterior fica no lugar e a rotina sai com o código 2.
"""

from collections.abc import Iterable, Mapping, Set
from datetime import date, timedelta
from typing import Any

from risco_energia_ce.errors import PublicationError
from risco_energia_ce.product.distributor_page import PAGE_KEYS

CHANCES = ("chance_semana", "chance_mes")
HOURS_OF_DAY = 24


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
    meses da ficha = meses do período menos os meses fora; e a página de cada distribuidora
    (`_check_pages`).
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
    _check_pages(data)


def _shares_sum_to_one(values: Iterable[float], where: str) -> None:
    """Parcelas de 4 casas somam 1, com folga de meia unidade da 4ª casa por parcela."""
    shares = [float(v) for v in values]
    total = sum(shares)
    if abs(total - 1) > 0.00005 * len(shares) + 1e-9:
        raise PublicationError(f"{where}: as parcelas somam {total:.4f}.")


def _check_series(where: str, page: Mapping[str, Any]) -> None:
    serie = page["serie"]
    years = [int(a["ano"]) for a in serie["anos"]]
    if years and years != list(range(years[0], years[0] + len(years))):
        raise PublicationError(f"{where}: anos da série fora de ordem ou com buraco: {years}.")
    marked = {int(a["ano"]): set(a["meses_sem_dado"]) for a in serie["anos"]}
    recent = serie["recente"]
    for month in page["dados"]["meses_sem_dado"]:
        m = date.fromisoformat(month)
        if m.year in marked:
            ok = month in marked[m.year]
        elif recent is not None and m.year == recent["ano"]:
            ok = m.month in recent["meses_fora"]
        else:
            ok = True
        if not ok:
            raise PublicationError(f"{where}: mês sem dado {month} não marcado na série.")
    for a in serie["anos"]:
        if a.get("expurgo") is not None:
            _shares_sum_to_one(a["expurgo"].values(), f"{where}, expurgo de {a['ano']}")
    if recent is not None:
        for side in ("atual", "anterior"):
            if recent[side].get("expurgo") is not None:
                _shares_sum_to_one(recent[side]["expurgo"].values(), f"{where}, expurgo {side}")


def _check_pages(data: Mapping[str, Any]) -> None:
    """Página de cada distribuidora (esquema 3): blocos, série, parcelas e cidades."""
    if "distribuidoras" not in data:
        raise PublicationError("Publicação sem `distribuidoras`.")
    without_sheet = {str(m["codigo"]) for m in data["sem_ficha"]}
    for item in data["distribuidoras"]:
        slug = item["codigo"]
        where = f"Distribuidora {slug}"
        page = item.get("pagina")
        if page is None:
            raise PublicationError(f"{where}: sem `pagina`.")
        absent = [k for k in PAGE_KEYS if k not in page]
        if absent:
            raise PublicationError(f"{where}: `pagina` sem {absent}.")
        _check_series(where, page)
        hours = page["carater"]["hora_inicio"]
        if hours is not None:
            if len(hours) != HOURS_OF_DAY:
                raise PublicationError(f"{where}: hora_inicio com {len(hours)} de 24 horas.")
            _shares_sum_to_one(hours, f"{where}, hora_inicio")
        own = {str(m["codigo"]) for m in data["municipios"] if slug in m["distribuidoras"]}
        for line in page["cidades"]["linhas"]:
            if str(line["codigo"]) not in own:
                raise PublicationError(f"{where}: cidade {line['codigo']} fora das fichas dela.")
        for city in page["cidades"]["sem_ficha"]:
            if str(city["codigo"]) not in without_sheet:
                raise PublicationError(f"{where}: {city['codigo']} não está nas cidades sem ficha.")
