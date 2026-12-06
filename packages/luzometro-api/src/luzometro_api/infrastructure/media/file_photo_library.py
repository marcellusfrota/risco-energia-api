"""Adaptador de `PhotoLibrary` numa pasta local (`LUZOMETRO_MEDIA_DIR`).

Em produção pode virar um armazenamento de objetos: os casos de uso só conhecem a porta.
"""

import logging
from pathlib import Path

from luzometro_api.domain.showcase import is_valid_photo_name

logger = logging.getLogger(__name__)


class FilePhotoLibrary:
    def __init__(self, directory: Path) -> None:
        self._dir = directory

    def _path(self, name: str) -> Path | None:
        # Só nomes simples (sem pastas): nada sai da pasta de fotos.
        return self._dir / name if is_valid_photo_name(name) else None

    def read_photo(self, name: str) -> bytes | None:
        path = self._path(name)
        if path is None:
            return None
        try:
            return path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError as exc:
            logger.error("media.read_failed name=%s error=%s", name, exc)
            return None

    def save_photo(self, name: str, content: bytes) -> None:
        path = self._path(name)
        if path is None:
            raise ValueError(f"nome de foto inválido: {name!r}")
        if path.exists() and path.stat().st_size == len(content):
            return  # o nome vem do conteúdo: mesmo nome e tamanho, mesma foto
        self._dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(content)
        tmp.replace(path)
        logger.info("media.saved name=%s bytes=%d", name, len(content))

    def delete_photo(self, name: str) -> None:
        path = self._path(name)
        if path is not None:
            path.unlink(missing_ok=True)
            logger.info("media.deleted name=%s", name)
