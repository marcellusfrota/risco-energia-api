"""Trazer do bucket os arquivos da rotina, para os mesmos lugares da máquina de origem."""

from collections.abc import Sequence
from pathlib import Path

from luzometro_api.application.bundle import (
    BundleEntry,
    BundleStore,
    TransferResult,
    file_key,
    resolve_inside,
    sha256_of,
)
from luzometro_api.domain.errors import BundleIntegrityError, StoredObjectNotFoundError

PARTIAL_SUFFIX = ".baixando"


class PullBundle:
    def __init__(self, store: BundleStore, root: Path) -> None:
        self._store = store
        self._root = root

    def execute(self, groups: Sequence[str]) -> TransferResult:
        """Baixa os grupos pedidos; o que já está igual em disco fica como está.

        Raises:
            StoredObjectNotFoundError: nenhum conjunto foi enviado, ou uma versão não existe mais.
            BundleIntegrityError: grupo desconhecido, caminho fora da raiz ou conteúdo trocado.
            StorageUnavailableError: o armazenamento não respondeu.
        """
        index = self._store.read_index()
        if not index:
            raise StoredObjectNotFoundError("O conjunto da rotina ainda não foi enviado.")
        unknown = sorted(set(groups) - {e.group for e in index})
        if unknown:
            raise BundleIntegrityError(f"Grupos que não estão no conjunto: {', '.join(unknown)}.")
        wanted = [(e, resolve_inside(self._root, e.path)) for e in index if e.group in groups]
        pending = [(e, t) for e, t in wanted if not t.is_file() or sha256_of(t) != e.sha256]
        for entry, target in pending:
            self._fetch(entry, target)
        return TransferResult(
            len(pending), len(wanted) - len(pending), sum(e.size for e, _ in pending)
        )

    def _fetch(self, entry: BundleEntry, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + PARTIAL_SUFFIX)
        try:
            self._store.download(file_key(entry.path), entry.version_id, partial)
            if sha256_of(partial) != entry.sha256:
                raise BundleIntegrityError(f"{entry.path} chegou diferente do que foi enviado.")
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
