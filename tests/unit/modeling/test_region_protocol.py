"""Condições do holdout de um estado: publicação até setembro e meses sem dado iguais."""

from datetime import date

from risco_energia_ce.modeling.region_protocol import FrozenRegionConfig, holdout_problems

FROZEN = FrozenRegionConfig(
    product_models={"semana": "J1", "mes": "J1"},
    missing_months={"p": (date(2026, 9, 1),), "o": ()},
    approved_on=date(2027, 1, 9),
    decision="D-052",
)


def test_holdout_runs_only_with_publication_and_the_same_gaps() -> None:
    ok = holdout_problems(FROZEN, {"p": 10, "o": 10}, {"p": (date(2026, 9, 1),), "o": ()})
    assert ok == []
    late = holdout_problems(FROZEN, {"p": 10, "o": 8}, {"p": (date(2026, 9, 1),)})
    assert len(late) == 1 and "o" in late[0]
    changed = holdout_problems(FROZEN, {"p": 10, "o": 10}, {"p": ()})
    assert len(changed) == 1 and "mudaram" in changed[0]


def test_sp_configuration_is_frozen_with_known_models() -> None:
    from risco_energia_ce.modeling.region_protocol import FROZEN as REAL

    sp = REAL["sp"]
    assert set(sp.product_models) == {"semana", "mes"}
    assert set(sp.product_models.values()) <= {"J1", "J1D"}
