"""Chances estimadas de interrupção relevante (D-024): estimativas, não aviso oficial."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Chances:
    """Chance de ao menos um dia com interrupção relevante na próxima semana e no próximo mês.
    `None` quando não há estimativa."""

    week: float | None
    month: float | None


NO_CHANCES = Chances(week=None, month=None)
