"""Leitura das entradas do modelo: meses sem dado no formato do relatório."""

from datetime import date

from risco_energia_ce.model_cli.inputs import as_months


def test_as_months_reads_the_gap_report() -> None:
    summary = {
        "cpfl_piratininga": {"meses_sem_dado": ["2022-06-01", "2026-09-01"]},
        "enel_sp": {"meses_sem_dado": []},
    }
    assert as_months(summary) == {
        "cpfl_piratininga": (date(2022, 6, 1), date(2026, 9, 1)),
        "enel_sp": (),
    }
