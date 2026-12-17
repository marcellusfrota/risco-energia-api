"""Adaptador da porta `SnapshotReader` para o arquivo de publicação de um estado, na pasta local.

A cada pedido, um `stat` do arquivo: se tamanho e data não mudaram, serve o que já está em
memória; se mudaram, relê, valida e troca. Um arquivo novo inválido (ou de outro estado) não
substitui o anterior.
"""

import logging
import os
import threading
from pathlib import Path

from luzometro_api.application.publishing import publication_name
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.domain.errors import SnapshotUnavailableError
from luzometro_api.infrastructure.publication.parse import parse_publication

logger = logging.getLogger(__name__)

_Key = tuple[int, int]  # tamanho, data de modificação (ns)


class FileSnapshotReader:
    def __init__(self, directory: Path, state: str) -> None:
        self._state = state
        self._file = directory / publication_name(state)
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
            snapshot = parse_publication(raw, self._state)
        except ValueError as exc:  # inclui ValidationError do pydantic
            logger.error("publication.invalid path=%s error=%s", self._file, exc)
            self._key = key  # não tenta de novo até o arquivo mudar
            return
        self._key, self._snapshot = key, snapshot
        logger.info(
            "publication.loaded state=%s version=%s generated_at=%s",
            self._state,
            snapshot.version,
            snapshot.generated_at,
        )
