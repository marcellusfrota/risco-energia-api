"""Instantâneo da publicação: tudo o que a API serve, numa versão só."""

from dataclasses import dataclass
from datetime import datetime

from luzometro_api.domain.meta import Meta
from luzometro_api.domain.municipality import Municipality
from luzometro_api.domain.state import StateOverview


@dataclass(frozen=True)
class Snapshot:
    version: str  # muda sempre que o conteúdo muda; vira o ETag
    generated_at: datetime
    meta: Meta
    state: StateOverview
    municipalities: tuple[Municipality, ...]

    def find_municipality(self, code: str) -> Municipality | None:
        return next((m for m in self.municipalities if m.code == code), None)


@dataclass(frozen=True)
class Versioned[T]:
    """Resultado de um caso de uso com a versão dos dados de onde ele saiu."""

    value: T
    version: str
