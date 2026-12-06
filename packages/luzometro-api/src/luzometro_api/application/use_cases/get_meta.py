"""Metadados: datas, calibração, cobertura, causas, quadra e aviso."""

from luzometro_api.application.ports import SnapshotReader
from luzometro_api.application.snapshot import Versioned
from luzometro_api.domain.meta import Meta


class GetMeta:
    def __init__(self, reader: SnapshotReader) -> None:
        self._reader = reader

    def execute(self) -> Versioned[Meta]:
        snapshot = self._reader.read()
        return Versioned(snapshot.meta, snapshot.version)
