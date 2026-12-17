"""Instantâneo da publicação de um estado: tudo o que a API serve dele, numa versão só."""

from dataclasses import dataclass
from datetime import datetime

from luzometro_api.domain.meta import Meta
from luzometro_api.domain.municipality import Municipality
from luzometro_api.domain.state import StateOverview
from luzometro_api.domain.without_sheet import MunicipalityWithoutSheet


@dataclass(frozen=True)
class Snapshot:
    version: str  # muda sempre que o conteúdo muda; vira o ETag
    generated_at: datetime
    meta: Meta
    state: StateOverview
    municipalities: tuple[Municipality, ...]
    without_sheet: tuple[MunicipalityWithoutSheet, ...]

    def find_municipality(self, code: str) -> Municipality | None:
        return next((m for m in self.municipalities if m.code == code), None)

    def find_without_sheet(self, code: str) -> MunicipalityWithoutSheet | None:
        return next((m for m in self.without_sheet if m.code == code), None)


@dataclass(frozen=True)
class Versioned[T]:
    """Resultado de um caso de uso com a versão dos dados de onde ele saiu."""

    value: T
    version: str
