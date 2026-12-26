"""Histórico das publicações no bucket de dados (D-066): cada uma na sua pasta, para sempre.

A pasta leva a hora em que a publicação foi gerada: repetir o envio grava o mesmo endereço, e
duas publicações do mesmo dia não se misturam.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

HISTORY_PREFIX = "historico/"
PUBLICATION_COPY = "publicacao.json"
CHANCES_COPY = "chances.json"


def history_folder(state: str, generated_at: datetime) -> str:
    return f"{HISTORY_PREFIX}{state}/{generated_at.astimezone(UTC):%Y-%m-%dT%H%M%SZ}/"


@dataclass(frozen=True)
class ForecastRecord:
    """A chance de cada circuito numa publicação, como o pipeline gravou."""

    generated_at: datetime  # a mesma hora da publicação a que pertence
    content: bytes


class ForecastRecordSource(Protocol):
    def load(self, state: str) -> ForecastRecord:
        """O registro local do estado.

        Raises:
            ForecastRecordUnavailableError: não existe, não abre ou não é um registro.
        """
        ...
