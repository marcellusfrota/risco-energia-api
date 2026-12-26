"""Trazer do bucket os arquivos de publicação que estão no ar (D-066).

A rotina na nuvem compara a publicação nova com esta cópia. A do conjunto de arquivos não
serve: depois de um envio pela metade, ela fica para trás do que o site mostra.
"""

from collections.abc import Iterable
from pathlib import Path

from luzometro_api.application.publishing import ObjectStore, publication_key, publication_name
from luzometro_api.domain.errors import StoredObjectNotFoundError

PARTIAL_SUFFIX = ".baixando"


class PullPublications:
    def __init__(self, store: ObjectStore, directory: Path) -> None:
        self._store = store
        self._directory = directory

    def execute(self, states: Iterable[str]) -> dict[str, int]:
        """Tamanho de cada estado. Só grava depois de baixar todos.

        Raises:
            StoredObjectNotFoundError: um estado ainda não está no ar.
            StorageUnavailableError: o armazenamento não respondeu ou recusou o pedido.
        """
        contents = {state: self._fetch(state) for state in states}
        self._directory.mkdir(parents=True, exist_ok=True)
        for state, content in contents.items():
            target = self._directory / publication_name(state)
            partial = target.with_name(target.name + PARTIAL_SUFFIX)
            partial.write_bytes(content)
            partial.replace(target)
        return {state: len(content) for state, content in contents.items()}

    def _fetch(self, state: str) -> bytes:
        stored = self._store.fetch(publication_key(state))
        if stored is None:  # só acontece com `etag`, que não é usado aqui
            raise StoredObjectNotFoundError(f"A publicação de {state.upper()} não veio.")
        return stored.content
