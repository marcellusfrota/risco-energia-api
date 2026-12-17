"""Os arquivos de publicação locais, lidos e validados para o envio ao bucket (D-040, D-054)."""

import logging
from pathlib import Path

from luzometro_api.application.publishing import LocalPublication, publication_name
from luzometro_api.domain.errors import SnapshotUnavailableError
from luzometro_api.infrastructure.publication.parse import parse_publication

logger = logging.getLogger(__name__)


class LocalPublicationSource:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def load(self, state: str) -> LocalPublication:
        file = self._directory / publication_name(state)
        try:
            raw = file.read_bytes()
        except FileNotFoundError as exc:
            raise SnapshotUnavailableError(
                f"Não achei o arquivo de publicação em {file}. Rode antes `risco update`."
            ) from exc
        except OSError as exc:
            raise SnapshotUnavailableError(f"Não consegui ler {file} ({exc.strerror}).") from exc
        try:
            snapshot = parse_publication(raw, state)
        except ValueError as exc:  # inclui ValidationError do pydantic
            logger.error("publication.invalid path=%s error=%s", file, exc)
            raise SnapshotUnavailableError(
                f"{file} não passou na validação; nada foi enviado."
            ) from exc
        return LocalPublication(raw, snapshot)
