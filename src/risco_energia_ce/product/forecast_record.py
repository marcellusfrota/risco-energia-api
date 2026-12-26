"""Registro das chances de cada publicação, circuito a circuito (D-066).

A publicação mostra só os circuitos das fichas, com 3 casas. Para medir o acerto depois,
quando a ANEEL publicar o mês, é preciso guardar a chance de todos, sem arredondar. O registro
sai com a mesma hora da publicação, que é o que liga um ao outro.
"""

import json
import logging
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from risco_energia_ce.errors import PublicationError
from risco_energia_ce.product.fit_key import code_version
from risco_energia_ce.product.publication import publication_file

logger = logging.getLogger(__name__)

RECORD_DIR = "previsoes"  # dentro da pasta da publicação; a API não lê
RECORD_VERSION = 1
HORIZONS = ("semana", "mes")


def _chances(forecast: pd.DataFrame) -> dict[str, float]:
    circuits = forecast["alimentador"].astype(str)
    repeated = sorted(set(circuits[circuits.duplicated()]))
    if repeated:
        raise PublicationError(f"Circuitos repetidos na previsão: {repeated[:5]}")
    return dict(zip(circuits, forecast["probabilidade"].astype(float), strict=True))


def _circuits(forecasts: Mapping[str, pd.DataFrame]) -> list[dict[str, Any]]:
    chances = {h: _chances(forecasts[h]) for h in HORIZONS}
    uneven = sorted(set(chances["semana"]) ^ set(chances["mes"]))
    if uneven:
        raise PublicationError(f"Circuitos sem a chance dos dois prazos: {uneven[:5]}")
    return [
        {"alimentador": c, **{h: chances[h][c] for h in HORIZONS}}
        for c in sorted(chances["semana"])
    ]


def forecast_record(
    data: Mapping[str, Any], forecasts: Mapping[str, pd.DataFrame], generated_at: datetime
) -> dict[str, Any]:
    """O registro de uma publicação: `data` é o bloco `dados` dela.

    Raises:
        PublicationError: circuito repetido, ou sem a chance de um dos prazos.
    """
    forecast = data["previsao"]
    return {
        "versao": RECORD_VERSION,
        "uf": data["uf"]["sigla"],
        "gerado_em": generated_at.isoformat(timespec="seconds"),
        **{k: forecast[k] for k in ("dados_ate", "semana_inicio", "mes_inicio")},
        "codigo": code_version(),
        "circuitos": _circuits(forecasts),
    }


def write_forecast_record(record: Mapping[str, Any], publication_dir: Path) -> Path:
    """Grava `<publication_dir>/previsoes/<uf>.json`, de uma vez."""
    final = publication_dir / RECORD_DIR / publication_file({"uf": {"sigla": record["uf"]}})
    tmp = final.with_name(final.name + ".tmp")
    try:
        final.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        tmp.write_text(text, encoding="utf-8", newline="\n")
        tmp.replace(final)
    except OSError as exc:
        raise PublicationError(f"Falha ao gravar as chances em {final}: {exc}") from exc
    finally:
        tmp.unlink(missing_ok=True)
    logger.info("forecast_record.written path=%s circuits=%d", final, len(record["circuitos"]))
    return final
