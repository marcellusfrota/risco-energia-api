"""Pico diário de carga do subsistema Nordeste, da curva de carga horária do ONS (D-032).

Cada linha do arquivo é uma hora: `id_subsistema`, `din_instante`, `val_cargaenergiahomwmed`
(MW médios na hora, como texto). O pico do dia é a maior hora; o subsistema Nordeste inclui o
Ceará e os demais estados da região.
"""

import logging
from pathlib import Path
from typing import Any

import pandas as pd

from risco_energia_ce.errors import DataSchemaError

logger = logging.getLogger(__name__)

SUBSYSTEM = "NE"
MIN_HOURS = 22  # dia com menos horas válidas fica de fora (pico pode ter faltado)


def daily_load(
    paths: list[Path], subsystem: str = SUBSYSTEM
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Tabela `data, carga_max_mw, carga_media_mw, horas` e contagens conferidas."""
    if not paths:
        raise DataSchemaError("Nenhum arquivo da curva de carga: rode `risco ons-load-download`.")
    raw = pd.concat([pd.read_parquet(p) for p in paths], ignore_index=True)
    sub = raw[raw["id_subsistema"] == subsystem].copy()
    sub["mw"] = pd.to_numeric(sub["val_cargaenergiahomwmed"], errors="coerce")
    non_numeric = int(sub["mw"].isna().sum())
    sub = sub[sub["mw"].notna()]
    sub["data"] = pd.to_datetime(sub["din_instante"]).dt.date
    g = sub.groupby("data")["mw"].agg(carga_max_mw="max", carga_media_mw="mean", horas="size")
    complete = g[g["horas"] >= MIN_HOURS]
    counts = {
        "linhas_lidas": len(raw),
        "linhas_do_subsistema": int((raw["id_subsistema"] == subsystem).sum()),
        "descartadas_nao_numericas": non_numeric,
        "dias": len(g),
        "dias_incompletos": len(g) - len(complete),
        "dias_mantidos": len(complete),
    }
    if counts["linhas_do_subsistema"] != len(sub) + non_numeric:
        raise DataSchemaError(f"Contagens da carga não fecham: {counts}")
    logger.info("ons.load %s", counts)
    return complete.reset_index().sort_values("data", ignore_index=True), counts
