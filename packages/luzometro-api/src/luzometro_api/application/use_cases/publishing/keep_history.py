"""Guardar no bucket uma cópia de cada publicação e das chances por circuito (D-066)."""

from collections.abc import Iterable
from dataclasses import dataclass

from luzometro_api.application.history import (
    CHANCES_COPY,
    PUBLICATION_COPY,
    ForecastRecordSource,
    history_folder,
)
from luzometro_api.application.publishing import JSON_TYPE, ObjectStore, PublicationSource
from luzometro_api.domain.errors import (
    ForecastRecordUnavailableError,
    SnapshotUnavailableError,
    StorageUnavailableError,
)


@dataclass(frozen=True)
class HistoryResult:
    state: str
    folder: str | None
    error: str | None  # mensagem em pt-BR quando algo não foi guardado


class KeepHistory:
    def __init__(
        self, source: PublicationSource, records: ForecastRecordSource, store: ObjectStore
    ) -> None:
        self._source = source
        self._records = records
        self._store = store

    def execute(self, state: str) -> str:
        """Devolve a pasta. A cópia da publicação vai mesmo que as chances faltem.

        Raises: SnapshotUnavailableError, ForecastRecordUnavailableError ou
        StorageUnavailableError.
        """
        publication = self._source.load(state)
        moment = publication.snapshot.generated_at
        folder = history_folder(state, moment)
        self._store.put(folder + PUBLICATION_COPY, publication.content, JSON_TYPE)
        record = self._records.load(state)
        if record.generated_at != moment:
            raise ForecastRecordUnavailableError(
                "As chances por circuito são de outra publicação e não foram guardadas."
            )
        self._store.put(folder + CHANCES_COPY, record.content, JSON_TYPE)
        return folder

    def execute_all(self, states: Iterable[str]) -> tuple[HistoryResult, ...]:
        """Cada estado sozinho: a falha de um não impede o outro."""
        results: list[HistoryResult] = []
        for state in states:
            try:
                results.append(HistoryResult(state, self.execute(state), None))
            except (
                SnapshotUnavailableError,
                ForecastRecordUnavailableError,
                StorageUnavailableError,
            ) as exc:
                results.append(HistoryResult(state, None, exc.message))
        return tuple(results)
