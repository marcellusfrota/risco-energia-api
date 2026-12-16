"""Janelas do estado: ordem das distribuidoras, circuitos publicados e meses sem dado."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.modeling.horizons import window_table
from risco_energia_ce.modeling.region_windows import (
    UNUSED_PANEL_COLUMNS,
    panel_windows,
    published_circuits,
    region_daily,
    region_windows,
    uses_missing_month,
    window_counts,
)
from tests.unit.modeling.test_horizons import panel, with_ml_columns


def write_panels(tmp: Path) -> dict[str, Path]:
    """Distribuidora "x" com os circuitos A e B; "y" com o C (até 30/03/2026)."""
    out = {}
    for slug, circuits in (("x", {"A": 0.3, "B": 0.1}), ("y", {"C": 0.2})):
        p = with_ml_columns(panel(date(2025, 11, 1), 150, circuits))
        p["ativo_desde"] = date(2025, 11, 1)
        out[slug] = tmp / f"painel_{slug}.parquet"
        p.to_parquet(out[slug], index=False)
    return out


def test_window_touching_a_missing_month_in_history_or_period() -> None:
    w = pd.DataFrame(
        {
            "distribuidora": ["p", "p", "o", "p", "p"],
            "inicio": pd.to_datetime(
                ["2026-08-03", "2026-08-31", "2026-09-07", "2027-10-01", "2027-11-01"]
            ),
            "fim_exclusivo": pd.to_datetime(
                ["2026-08-10", "2026-09-07", "2026-09-14", "2027-11-01", "2027-12-01"]
            ),
        }
    )
    hit = uses_missing_month(w, {"p": [date(2026, 9, 1)]})
    # 4ª: o histórico de out/2027 (365 dias até 31/08/2027) começa em 01/09/2026.
    assert hit.tolist() == [False, True, False, True, False]


def test_published_circuits_follow_the_dominant_municipality() -> None:
    circuits = pd.DataFrame(
        {
            "distribuidora": ["x", "x", "y"],
            "alimentador": ["A", "B", "C"],
            "municipio_ibge": ["3500105", "3500204", "3500105"],
        }
    )
    assert published_circuits(circuits, {"3500105"}) == {"x": {"A"}, "y": {"C"}}


def test_region_windows_and_daily_rows(tmp_path: Path) -> None:
    panels = write_panels(tmp_path)
    missing = {"y": [date(2026, 1, 1)]}
    w = region_windows(panels, "mes", {"x": {"A"}}, missing)
    assert isinstance(w.index, pd.RangeIndex)
    assert w["distribuidora"].drop_duplicates().tolist() == ["x", "y"]
    assert set(w.loc[w["publicado"], "alimentador"]) == {"A"}
    # Meses inteiros de nov/2025 a fev/2026; jan/2026 de "y" sem dado: jan e fev ficam fora.
    assert w.loc[w["distribuidora"] == "y", "utilizavel"].tolist() == [True, True, False, False]
    counts = window_counts(w)
    assert counts == {
        "janelas": 12,
        "utilizaveis": 10,
        "publicadas": 4,
        "circuitos": 3,
        "circuitos_publicados": 1,
    }
    daily = region_daily(panels, missing)
    jan = (daily["dia"] >= "2026-01-01") & (daily["dia"] < "2026-02-01")
    assert int(jan.sum()) == 31 * 2  # só os dois circuitos de "x"


@pytest.mark.parametrize("horizon", ["semana", "mes"])
def test_windows_in_batches_match_the_whole_panel(tmp_path: Path, horizon: str) -> None:
    # Em lotes, o pico de memória acompanha o lote e não o painel (2026-12-16); cada circuito
    # é independente em `window_table`, então o resultado tem de ser o mesmo.
    p = with_ml_columns(panel(date(2025, 11, 1), 150, {"C": 0.2, "A": 0.3, "B": 0.1}))
    p["ativo_desde"] = date(2025, 11, 1)
    path = tmp_path / "painel.parquet"
    p.to_parquet(path, index=False)
    columns = [c for c in p.columns if c not in UNUSED_PANEL_COLUMNS]
    whole = window_table(pd.read_parquet(path, columns=columns), horizon)
    pd.testing.assert_frame_equal(panel_windows(path, horizon, batch=2), whole)
