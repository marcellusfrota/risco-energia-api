"""Configuração congelada do modelo de cada estado e condições do holdout (desenho §6).

A configuração entra aqui só depois da aprovação do usuário, antes do holdout, como na
D-022 do Ceará. Sem ela, `risco model holdout` recusa rodar.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from risco_energia_ce.modeling.protocol import HOLDOUT_MONTHS


@dataclass(frozen=True)
class FrozenRegionConfig:
    product_models: Mapping[str, str]  # por horizonte: "J1" ou "J1D"
    missing_months: Mapping[str, tuple[date, ...]]  # meses sem dado no congelamento
    approved_on: date  # aprovação do usuário
    decision: str  # decisão registrada em docs/decisoes.md


# Preenchido no congelamento, com a aprovação do usuário.
FROZEN: dict[str, FrozenRegionConfig] = {
    # J1D atendeu à regra pré-registrada nos dois horizontes na validação de jan–jun/2026.
    "sp": FrozenRegionConfig(
        product_models={"semana": "J1D", "mes": "J1D"},
        missing_months={
            "cpfl_piratininga": (date(2022, 6, 1), date(2024, 10, 1), date(2026, 9, 1)),
        },
        approved_on=date(2026, 12, 16),
        decision="D-052",
    ),
}


def holdout_problems(
    frozen: FrozenRegionConfig,
    last_published: Mapping[str, int | None],
    missing_now: Mapping[str, tuple[date, ...]],
) -> list[str]:
    """Motivos para não rodar o holdout; a lista vazia libera a avaliação única.

    `last_published`: último mês com volume no arquivo de 2026 de cada distribuidora (D-047).
    O holdout só roda com todas publicadas até setembro de 2026 (desenho §6) e com os mesmos
    meses sem dado do congelamento.
    """
    problems = []
    last_holdout = max(HOLDOUT_MONTHS).month
    late = sorted(s for s, m in last_published.items() if m is None or m < last_holdout)
    if late:
        problems.append(f"distribuidoras sem publicação até setembro de 2026: {', '.join(late)}")
    now = {s: tuple(ms) for s, ms in missing_now.items() if ms}
    then = {s: tuple(ms) for s, ms in frozen.missing_months.items() if ms}
    if now != then:
        problems.append(f"meses sem dado mudaram desde o congelamento: antes {then}, agora {now}")
    return problems
