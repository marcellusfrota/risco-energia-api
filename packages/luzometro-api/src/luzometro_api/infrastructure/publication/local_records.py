"""As chances por circuito que o pipeline grava ao lado da publicação (`previsoes/`)."""

import json
from datetime import datetime
from pathlib import Path

from luzometro_api.application.history import ForecastRecord
from luzometro_api.application.publishing import publication_name
from luzometro_api.domain.errors import ForecastRecordUnavailableError

RECORD_DIR = "previsoes"


class LocalForecastRecords:
    def __init__(self, publication_dir: Path) -> None:
        self._directory = publication_dir / RECORD_DIR

    def load(self, state: str) -> ForecastRecord:
        file = self._directory / publication_name(state)
        try:
            raw = file.read_bytes()
            generated_at = datetime.fromisoformat(json.loads(raw)["gerado_em"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ForecastRecordUnavailableError(
                f"Não achei as chances por circuito de {state} em {file}."
            ) from exc
        return ForecastRecord(generated_at, raw)
