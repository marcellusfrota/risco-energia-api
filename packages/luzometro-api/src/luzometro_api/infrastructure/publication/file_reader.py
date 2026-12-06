"""Adaptador da porta `SnapshotReader` para a pasta de publicação local.

A cada pedido, um `stat` do arquivo: se tamanho e data não mudaram, serve o que já está em
memória; se mudaram, relê, valida e troca. Um arquivo novo inválido não substitui o anterior.
"""

import hashlib
import logging
import os
import threading
from pathlib import Path

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.domain.errors import SnapshotUnavailableError
from luzometro_api.infrastructure.publication.mapper import to_snapshot
from luzometro_api.infrastructure.publication.schema import PublicationFile

logger = logging.getLogger(__name__)

PUBLICATION_FILE = "luzometro.json"

_Key = tuple[int, int]  # tamanho, data de modificação (ns)


class FileSnapshotReader:
    def __init__(self, directory: Path) -> None:
        self._file = directory / PUBLICATION_FILE
        self._lock = threading.Lock()
        self._key: _Key | None = None
        self._snapshot: Snapshot | None = None

    def read(self) -> Snapshot:
        with self._lock:
            self._refresh()
            if self._snapshot is None:
                raise SnapshotUnavailableError()
            return self._snapshot

    def _refresh(self) -> None:
        try:
            stat = self._file.stat()
        except FileNotFoundError:
            if self._snapshot is None:
                logger.warning("publication.missing path=%s", self._file)
            return
        except OSError as exc:
            logger.error("publication.stat_failed path=%s error=%s", self._file, exc)
            return
        if (stat.st_size, stat.st_mtime_ns) == self._key:
            return
        try:
            with self._file.open("rb") as fh:
                opened = os.fstat(fh.fileno())
                raw = fh.read()
        except OSError as exc:  # p. ex. o pipeline trocando o arquivo: tenta no próximo pedido
            logger.warning("publication.read_failed path=%s error=%s", self._file, exc)
            return
        key = (opened.st_size, opened.st_mtime_ns)
        try:
            version = hashlib.sha256(raw).hexdigest()
            snapshot = to_snapshot(PublicationFile.model_validate_json(raw), version)
        except ValueError as exc:  # inclui ValidationError do pydantic
            logger.error("publication.invalid path=%s error=%s", self._file, exc)
            self._key = key  # não tenta de novo até o arquivo mudar
            return
        self._key, self._snapshot = key, snapshot
        logger.info("publication.loaded version=%s generated_at=%s", version, snapshot.generated_at)
