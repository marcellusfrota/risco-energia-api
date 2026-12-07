"""Do arquivo de publicação ao instantâneo: valida e calcula a versão (sha256 dos bytes)."""

import hashlib

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.infrastructure.publication.mapper import to_snapshot
from luzometro_api.infrastructure.publication.schema import PublicationFile


def parse_publication(raw: bytes) -> Snapshot:
    """Raises:
    ValueError: o arquivo não passa na validação (inclui `ValidationError` do pydantic).
    """
    version = hashlib.sha256(raw).hexdigest()
    return to_snapshot(PublicationFile.model_validate_json(raw), version)
