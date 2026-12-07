"""O arquivo de publicação local, lido e validado para o envio ao bucket (D-040)."""

import logging
from pathlib import Path

from luzometro_api.application.publishing import LocalPublication
from luzometro_api.domain.errors import SnapshotUnavailableError
from luzometro_api.infrastructure.publication.file_reader import PUBLICATION_FILE
from luzometro_api.infrastructure.publication.parse import parse_publication

logger = logging.getLogger(__name__)


class LocalPublicationSource:
    def __init__(self, directory: Path) -> None:
        self._file = directory / PUBLICATION_FILE

    def load(self) -> LocalPublication:
        try:
            raw = self._file.read_bytes()
        except FileNotFoundError as exc:
            raise SnapshotUnavailableError(
                f"Não achei o arquivo de publicação em {self._file}. Rode antes `risco update`."
            ) from exc
        except OSError as exc:
            raise SnapshotUnavailableError(
                f"Não consegui ler {self._file} ({exc.strerror})."
            ) from exc
        try:
            snapshot = parse_publication(raw)
        except ValueError as exc:  # inclui ValidationError do pydantic
            logger.error("publication.invalid path=%s error=%s", self._file, exc)
            raise SnapshotUnavailableError(
                f"{self._file} não passou na validação; nada foi enviado."
            ) from exc
        return LocalPublication(raw, snapshot)
