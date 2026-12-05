"""Pico diário de carga do Nordeste: maior hora, dias incompletos fora, contagens."""

from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.ingestion.ons_load import daily_load


def test_daily_load_takes_the_peak_hour_and_drops_incomplete_days(tmp_path: Path) -> None:
    hours = pd.date_range("2024-03-01", periods=24, freq="h")
    rows = [
        {"id_subsistema": "NE", "din_instante": h, "val_cargaenergiahomwmed": str(10000 + h.hour)}
        for h in hours
    ]
    rows += [
        {"id_subsistema": "SE", "din_instante": h, "val_cargaenergiahomwmed": "99999"}
        for h in hours
    ]
    # 2 de março: só 3 horas (incompleto) e uma hora não numérica
    rows += [
        {
            "id_subsistema": "NE",
            "din_instante": pd.Timestamp("2024-03-02 0:00") + pd.Timedelta(hours=i),
            "val_cargaenergiahomwmed": v,
        }
        for i, v in enumerate(["9000", "9100", "x"])
    ]
    path = tmp_path / "CURVA_CARGA_2024.parquet"
    pd.DataFrame(rows).to_parquet(path)
    daily, counts = daily_load([path])
    assert daily.to_dict(orient="records") == [
        {
            "data": pd.Timestamp("2024-03-01").date(),
            "carga_max_mw": 10023.0,
            "carga_media_mw": 10011.5,
            "horas": 24,
        }
    ]
    assert counts["descartadas_nao_numericas"] == 1 and counts["dias_incompletos"] == 1


def test_daily_load_requires_files() -> None:
    with pytest.raises(DataSchemaError):
        daily_load([])
