"""Distribuidoras de um estado e as notas do teste final (D-054).

Uma nota existe quando a distribuidora, medida sozinha no teste final, não cumpre um critério do
gate naquele horizonte. A nota leva o código do critério, o valor medido e o limite; o texto
para o público fica no front.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class DistributorRef:
    code: str  # identificador estável, p. ex. "enel_sp"
    name: str  # nome curto da ANEEL, p. ex. "Enel SP"


@dataclass(frozen=True)
class Note:
    criterion: str  # p. ex. "ece", "roc_auc"
    value: float
    limit: float


@dataclass(frozen=True)
class HorizonNotes:
    week: tuple[Note, ...]
    month: tuple[Note, ...]


@dataclass(frozen=True)
class Distributor:
    code: str
    name: str
    notes: HorizonNotes

    @property
    def ref(self) -> DistributorRef:
        return DistributorRef(self.code, self.name)
