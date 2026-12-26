"""O que a rotina tem a fazer hoje: nada, publicar a semana ou o mês novo, ou remontar."""

from datetime import date

import pytest

from risco_energia_ce.errors import SourceUnavailableError
from risco_energia_ce.product.due import CATALOG_WAITS_S, Action, due, plan_with_retries
from risco_energia_ce.product.update import UpdatePlan

NOTHING_NEW = UpdatePlan(changed=(), new_years=(), missing=())
# O que estava no ar em 22/12/2026, uma terça-feira.
WINDOWS = {"semana_inicio": "2026-12-28", "mes_inicio": "2027-01-01"}
PUBLISHED = {"ce": WINDOWS, "sp": WINDOWS}


@pytest.mark.parametrize(
    ("today", "action"),
    [
        (date(2026, 12, 26), Action.NONE),
        (date(2026, 12, 28), Action.NONE),  # segunda: a semana publicada começa hoje
        (date(2026, 12, 29), Action.PUBLISH),
        (date(2027, 1, 2), Action.PUBLISH),
    ],
)
def test_action_follows_the_week_and_the_month(today: date, action: Action) -> None:
    result = due(PUBLISHED, today, NOTHING_NEW)
    assert result.action is action
    assert bool(result.reasons) is (action is Action.PUBLISH)
    assert result.catalog_ok


def test_only_the_month_turning_is_enough() -> None:
    published = {
        uf: {"semana_inicio": "2027-02-08", "mes_inicio": "2027-02-01"} for uf in PUBLISHED
    }
    result = due(published, date(2027, 2, 2), NOTHING_NEW)
    assert result.action is Action.PUBLISH
    assert len(result.reasons) == 2  # um motivo por estado, só o do mês
    assert all("mês" in reason for reason in result.reasons)


def test_one_outdated_state_is_enough() -> None:
    published = {"ce": {"semana_inicio": "2027-01-04", "mes_inicio": "2027-01-01"}, "sp": WINDOWS}
    result = due(published, date(2026, 12, 29), NOTHING_NEW)
    assert result.action is Action.PUBLISH
    assert [reason[:2] for reason in result.reasons] == ["SP"]


def test_a_state_never_published_is_due() -> None:
    result = due({"ce": WINDOWS, "sp": {}}, date(2026, 12, 26), NOTHING_NEW)
    assert result.action is Action.PUBLISH


@pytest.mark.parametrize("today", [date(2026, 12, 26), date(2026, 12, 29)])
def test_a_new_aneel_file_rebuilds_on_any_day(today: date) -> None:
    result = due(PUBLISHED, today, UpdatePlan(changed=(2026,), new_years=(), missing=()))
    assert result.action is Action.REBUILD
    assert "2026" in result.reasons[0]


def test_aneel_offline_still_publishes_the_new_week() -> None:
    result = due(PUBLISHED, date(2026, 12, 29), None)
    assert result.action is Action.PUBLISH
    assert not result.catalog_ok


def test_aneel_offline_with_nothing_due() -> None:
    result = due(PUBLISHED, date(2026, 12, 26), None)
    assert result.action is Action.NONE
    assert not result.catalog_ok


def test_unknown_or_missing_years_only_warn() -> None:
    plan = UpdatePlan(changed=(), new_years=(2027,), missing=(2019,))
    result = due(PUBLISHED, date(2026, 12, 26), plan)
    assert result.action is Action.NONE
    assert ["2027" in result.reasons[0], "2019" in result.reasons[1]] == [True, True]


def test_catalog_retries_then_gives_up() -> None:
    waits: list[float] = []
    calls: list[int] = []

    def offline() -> UpdatePlan:
        calls.append(1)
        raise SourceUnavailableError("fora do ar")

    assert plan_with_retries(offline, waits.append) is None
    assert waits == [30, 120, 300, 450] == list(CATALOG_WAITS_S)
    assert len(calls) == 5


def test_catalog_stops_at_the_first_answer() -> None:
    waits: list[float] = []
    answers = iter([SourceUnavailableError("fora do ar"), NOTHING_NEW])

    def fetch() -> UpdatePlan:
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert plan_with_retries(fetch, waits.append) is NOTHING_NEW
    assert waits == [30]
