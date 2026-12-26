"""Levar ao bucket os arquivos da rotina que mudaram e, por último, o índice."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from luzometro_api.application.bundle import (
    BundleEntry,
    BundleStore,
    TransferResult,
    file_key,
    resolve_inside,
    sha256_of,
)
from luzometro_api.domain.errors import BundleIntegrityError


class PushBundle:
    def __init__(self, store: BundleStore, root: Path) -> None:
        self._store = store
        self._root = root

    def execute(self, files: Mapping[str, Sequence[str]]) -> TransferResult:
        """Envia os grupos de `files`; os grupos que não estão nela continuam como estavam.

        Raises:
            BundleIntegrityError: arquivo ausente ou caminho fora da raiz (nada é enviado).
            StorageUnavailableError: o armazenamento não respondeu; vale o conjunto anterior.
        """
        listed = [(group, p, self._existing(p)) for group, paths in files.items() for p in paths]
        previous = self._store.read_index()
        known = {e.path: e for e in previous}
        entries = {e.path: e for e in previous if e.group not in files}
        changed = size = 0
        for group, path, source in listed:
            digest, before = sha256_of(source), known.get(path)
            if before is not None and before.sha256 == digest:
                entries[path] = BundleEntry(path, group, digest, before.size, before.version_id)
                continue
            length = source.stat().st_size
            version = self._store.upload(source, file_key(path))
            entries[path] = BundleEntry(path, group, digest, length, version)
            changed, size = changed + 1, size + length
        index = tuple(entries[path] for path in sorted(entries))
        if index != previous:
            self._store.write_index(index)
        return TransferResult(changed, len(listed) - changed, size)

    def _existing(self, path: str) -> Path:
        source = resolve_inside(self._root, path)
        if not source.is_file():
            raise BundleIntegrityError(f"{path} não existe; nada foi enviado.")
        return source
