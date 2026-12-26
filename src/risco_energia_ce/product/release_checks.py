"""Travas entre a publicação que está no ar e a nova (D-066).

`publication_checks` diz se um arquivo é coerente por dentro. Aqui a pergunta é outra: a
troca faz sentido? Na nuvem ninguém olha antes de publicar.
"""

import shutil
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

from risco_energia_ce.product.forecast import next_windows

NAMES_SHOWN = 5
WINDOW_NAMES = {"semana": "a semana", "mes": "o mês"}


def _day(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d/%m/%Y}"


def _lost(
    key: str, one: str, many: str, previous: Mapping[str, Any], new: Mapping[str, Any]
) -> list[str]:
    kept = {str(item["codigo"]) for item in new[key]}
    names = [str(item["nome"]) for item in previous[key] if str(item["codigo"]) not in kept]
    if not names:
        return []
    shown = ", ".join(names[:NAMES_SHOWN])
    rest = f" e mais {len(names) - NAMES_SHOWN}" if len(names) > NAMES_SHOWN else ""
    return [f"{len(names)} {one if len(names) == 1 else many}: {shown}{rest}"]


def _windows(new: Mapping[str, Any], today: date) -> list[str]:
    forecast = new["previsao"]
    return [
        f"{WINDOW_NAMES[horizon]} começa em {_day(forecast[f'{horizon}_inicio'])}, "
        f"e o certo hoje é {start:%d/%m/%Y}"
        for horizon, start in next_windows(today).items()
        if forecast[f"{horizon}_inicio"] != start.isoformat()
    ]


def release_problems(
    previous: Mapping[str, Any] | None, new: Mapping[str, Any], today: date
) -> tuple[str, ...]:
    """Motivos para não publicar `new` (bloco `dados`) no lugar de `previous`; vazio, pode.

    Sem `previous` (primeira publicação do estado), só a semana e o mês são conferidos.
    """
    problems = _windows(new, today)
    if previous is None:
        return tuple(problems)
    before, after = previous["previsao"]["dados_ate"], new["previsao"]["dados_ate"]
    if date.fromisoformat(after) < date.fromisoformat(before):
        problems.append(
            f"os dados voltaram no tempo: iam até {_day(before)}, e agora {_day(after)}"
        )
    problems += _lost("municipios", "cidade sem ficha", "cidades sem ficha", previous, new)
    problems += _lost(
        "distribuidoras", "distribuidora a menos", "distribuidoras a menos", previous, new
    )
    return tuple(problems)


def restore_publication(previous: Path, final: Path) -> None:
    """Põe a publicação anterior de volta; a troca é de uma vez, sem arquivo pela metade.

    Sem anterior, o arquivo barrado sai: nada dele pode ir ao ar.
    """
    if not previous.exists():
        final.unlink(missing_ok=True)
        return
    tmp = final.with_name(final.name + ".tmp")
    shutil.copyfile(previous, tmp)
    tmp.replace(final)
