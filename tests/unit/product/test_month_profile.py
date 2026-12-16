"""Perfil dos meses (D-054 §5.4): cada mês do ano vale pelos anos em que tem dado."""

from datetime import date

import pandas as pd
import pytest

from risco_energia_ce.product.month_profile import reweight_missing_months

PROFILE = (date(2018, 1, 1), date(2026, 1, 1))  # 8 anos
PIRATININGA = (date(2022, 6, 1), date(2024, 10, 1), date(2026, 9, 1))


def _monthly() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "municipio_ibge": ["3550308"] * 3,
            "chave": [6, 9, 10],
            "uc_horas": [70.0, 80.0, 70.0],
        }
    )


def test_missing_months_inside_the_profile_are_scaled() -> None:
    out = reweight_missing_months(_monthly(), PROFILE, PIRATININGA).set_index("chave")
    assert out.loc[6, "uc_horas"] == pytest.approx(80.0)  # 70 × 8/7
    assert out.loc[10, "uc_horas"] == pytest.approx(80.0)
    # set/2026 fica fora do perfil (2018 a 2025): setembro não muda.
    assert out.loc[9, "uc_horas"] == 80.0


def test_without_missing_months_nothing_changes() -> None:
    pd.testing.assert_frame_equal(reweight_missing_months(_monthly(), PROFILE, ()), _monthly())


def test_a_month_missing_in_every_year_weighs_zero() -> None:
    every_june = tuple(date(y, 6, 1) for y in range(2018, 2026))
    out = reweight_missing_months(_monthly(), PROFILE, every_june).set_index("chave")
    assert out.loc[6, "uc_horas"] == 0.0
