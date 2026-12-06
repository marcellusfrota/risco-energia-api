"""Estado do serviço, para monitoramento: responde mesmo sem dados."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from luzometro_api.application.ports import SnapshotReader
from luzometro_api.domain.errors import SnapshotUnavailableError


@dataclass(frozen=True)
class Health:
    status: Literal["ok", "unavailable"]
    version: str | None
    generated_at: datetime | None
    data_until: date | None


UNAVAILABLE = Health(status="unavailable", version=None, generated_at=None, data_until=None)


class GetHealth:
    def __init__(self, reader: SnapshotReader) -> None:
        self._reader = reader

    def execute(self) -> Health:
        try:
            snapshot = self._reader.read()
        except SnapshotUnavailableError:
            return UNAVAILABLE
        return Health(
            status="ok",
            version=snapshot.version,
            generated_at=snapshot.generated_at,
            data_until=snapshot.meta.forecast.data_until,
        )
