"""Cópia local de um objeto do bucket, conferida no máximo uma vez por intervalo (D-040).

Na Lambda, a API lê arquivos em /tmp como lê as pastas no desenvolvimento; este espelho os
mantém em dia com um GET condicional pelo ETag. Se o bucket falha, a cópia que já existe
continua valendo; sem cópia, quem lê o arquivo responde 503, como hoje.
"""

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

from luzometro_api.application.publishing import ObjectStore
from luzometro_api.domain.errors import StorageUnavailableError, StoredObjectNotFoundError

logger = logging.getLogger(__name__)


def write_atomically(path: Path, content: bytes) -> None:
    """Grava ao lado e troca de uma vez: quem lê vê o arquivo velho ou o novo, nunca metade."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(content)
    tmp.replace(path)


class MirroredFile:
    def __init__(
        self,
        store: ObjectStore,
        key: str,
        path: Path,
        *,
        interval_s: float,
        on_change: Callable[[], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._store = store
        self._key = key
        self._path = path
        self._interval = interval_s
        self._on_change = on_change
        self._clock = clock
        self._etag: str | None = None
        self._checked_at: float | None = None
        self._lock = threading.Lock()

    def refresh(self) -> None:
        """Confere o bucket se o intervalo já passou desde a última conferência (com ou sem
        sucesso). Nunca levanta erro: as falhas ficam no log."""
        with self._lock:
            now = self._clock()
            if self._checked_at is not None and now - self._checked_at < self._interval:
                return
            self._checked_at = now
            self._sync()

    def _sync(self) -> None:
        # Sem a cópia local (instância nova ou arquivo apagado), pede o objeto inteiro.
        etag = self._etag if self._path.exists() else None
        try:
            fetched = self._store.fetch(self._key, etag)
        except StoredObjectNotFoundError:
            logger.warning("mirror.missing key=%s", self._key)
            return
        except StorageUnavailableError as exc:
            logger.warning("mirror.unavailable key=%s error=%s", self._key, exc.message)
            return
        if fetched is None:
            return
        try:
            write_atomically(self._path, fetched.content)
        except OSError as exc:
            logger.error("mirror.write_failed path=%s error=%s", self._path, exc)
            return
        self._etag = fetched.etag
        if self._on_change is not None:
            self._on_change()
        logger.info(
            "mirror.updated key=%s bytes=%d etag=%s", self._key, len(fetched.content), fetched.etag
        )
