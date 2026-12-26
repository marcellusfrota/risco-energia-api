"""O que a rotina na nuvem tem a fazer hoje (D-066): nada, publicar ou remontar.

A chance publicada só muda quando a semana ou o mês vira. Fora disso, só um arquivo novo da
ANEEL pede trabalho.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.product.forecast import next_windows
from risco_energia_ce.product.update import UpdatePlan

logger = logging.getLogger(__name__)

CATALOG_WAITS_S = (30, 120, 300, 450)  # 15 minutos no total
WINDOW_NAMES = {"semana": "a semana", "mes": "o mês"}


class Action(StrEnum):
    NONE = "nada"
    PUBLISH = "publicar"  # semana ou mês novo, com os dados que já temos
    REBUILD = "remontar"  # arquivo novo da ANEEL


@dataclass(frozen=True)
class DueResult:
    action: Action
    reasons: tuple[str, ...]
    catalog_ok: bool


def due(
    published: Mapping[str, Mapping[str, str]], today: date, plan: UpdatePlan | None
) -> DueResult:
    """Decide pelo bloco `previsao` publicado de cada estado e pelo catálogo da ANEEL.

    `plan=None` quer dizer ANEEL fora do ar: a semana e o mês continuam sendo atualizados.
    """
    outdated = [
        f"{uf.upper()}: {WINDOW_NAMES[horizon]} no ar começa em "
        f"{forecast.get(f'{horizon}_inicio', 'data ausente')}, e o certo hoje é {start}"
        for uf, forecast in published.items()
        for horizon, start in next_windows(today).items()
        if forecast.get(f"{horizon}_inicio") != start.isoformat()
    ]
    if plan is None:
        return DueResult(Action.PUBLISH if outdated else Action.NONE, tuple(outdated), False)
    changed = [f"arquivo novo da ANEEL de {year}" for year in plan.changed]
    notices = [
        *(f"{y} apareceu no catálogo: conferir o esquema antes de incluir" for y in plan.new_years),
        *(f"{y} sumiu do catálogo: segue a versão que já temos" for y in plan.missing),
    ]
    action = Action.REBUILD if changed else Action.PUBLISH if outdated else Action.NONE
    return DueResult(action, (*changed, *outdated, *notices), True)


def plan_with_retries(
    fetch: Callable[[], UpdatePlan], sleep: Callable[[float], None]
) -> UpdatePlan | None:
    """O que mudou no catálogo, com novas tentativas; `None` se a ANEEL não responder."""
    for wait in (*CATALOG_WAITS_S, None):
        try:
            return fetch()
        except RiscoEnergiaError as exc:
            logger.warning("due.catalog_failed next_try_s=%s error=%s", wait, exc)
        if wait is not None:
            sleep(wait)
    return None
