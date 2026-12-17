"""Ficha do município e dos seus circuitos.

Privacidade (LGPD): circuito com poucos consumidores aparece só pelo código, sem nenhum
indicador, porque o número se aproximaria do dado de uma pessoa ou empresa.
"""

import re
import unicodedata
from dataclasses import dataclass

from luzometro_api.domain.distributors import DistributorRef
from luzometro_api.domain.forecast import NO_CHANCES, Chances
from luzometro_api.domain.season import SeasonEntry

_CODE = re.compile(r"[0-9]{7}")


def is_municipality_code(value: str) -> bool:
    """Código do IBGE: exatamente 7 algarismos."""
    return _CODE.fullmatch(value) is not None


def name_sort_key(name: str) -> str:
    """Ordem alfabética como as pessoas esperam: sem acento e sem diferença de caixa."""
    decomposed = unicodedata.normalize("NFKD", name)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


@dataclass(frozen=True)
class Highlights:
    peak_month: int | None  # 1 a 12
    # Fração das horas sem energia entre fevereiro e maio; nula onde não há quadra chuvosa (SP).
    rainy_season_share: float | None
    main_cause: int | None  # índice em Meta.causes


@dataclass(frozen=True)
class Circuit:
    code: str
    hidden: bool
    customers: int | None
    hours: float | None
    interruptions: float | None
    relevant_days: int | None
    chances: Chances

    @classmethod
    def hidden_circuit(cls, code: str) -> "Circuit":
        """Circuito abaixo do mínimo de consumidores: só o código."""
        return cls(code, True, None, None, None, None, NO_CHANCES)


@dataclass(frozen=True)
class Municipality:
    code: str
    name: str
    circuit_count: int
    customers: int
    hours: float | None  # horas sem energia por consumidor no período da ficha
    interruptions: float | None  # interrupções por consumidor no período da ficha
    position: int  # 1 = mais horas sem energia no estado
    chances: Chances
    month_shares: tuple[float, ...]  # 12 frações, janeiro a dezembro
    cause_shares: tuple[float, ...]  # na ordem de Meta.causes
    circuits: tuple[Circuit, ...]
    season: SeasonEntry | None
    highlights: Highlights
    state: str  # sigla em minúsculas do estado do arquivo
    distributors: tuple[DistributorRef, ...]  # uma ou duas
