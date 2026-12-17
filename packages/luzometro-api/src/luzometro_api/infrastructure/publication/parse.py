"""Do arquivo de publicação ao instantâneo: valida, confere o estado e calcula a versão (sha256
dos bytes)."""

import hashlib

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.infrastructure.publication.mapper import to_snapshot
from luzometro_api.infrastructure.publication.schema import PublicationFile


def parse_publication(raw: bytes, state: str) -> Snapshot:
    """Raises:
    ValueError: o arquivo não passa na validação (inclui `ValidationError` do pydantic) ou traz
        os dados de outro estado.
    """
    version = hashlib.sha256(raw).hexdigest()
    snapshot = to_snapshot(PublicationFile.model_validate_json(raw), version)
    if snapshot.meta.state.code != state:
        raise ValueError(f"o arquivo de {state} traz os dados de {snapshot.meta.state.code}")
    return snapshot
