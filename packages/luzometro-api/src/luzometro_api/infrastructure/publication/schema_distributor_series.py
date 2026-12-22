"""Série ao longo dos anos e caráter das interrupções na página de uma distribuidora (esquema 3,
D-056), com os nomes que o pipeline grava. Um valor nulo é um número que o pipeline não calcula
(ano sem dado, período curto demais)."""

from datetime import date
from typing import Annotated

from pydantic import Field

from luzometro_api.infrastructure.publication.schema_base import FileModel, Number

Month = Annotated[int, Field(ge=1, le=12)]
HourShares = Annotated[list[float], Field(min_length=24, max_length=24)]


class ExpurgoFile(FileModel):
    sem_expurgo: float
    dia_critico: float
    emergencia: float
    origem_externa: float
    outros: float


class YearFile(FileModel):
    ano: int
    horas: Number
    interrupcoes: Number
    meses_sem_dado: list[date]
    piores_dias_parcela: Number
    expurgo: ExpurgoFile | None


class PeriodFile(FileModel):
    horas: Number
    interrupcoes: Number
    expurgo: ExpurgoFile | None


class PreviousPeriodFile(PeriodFile):
    ano: int


class RecentFile(FileModel):
    ano: int
    rotulo: str
    meses_fora: list[Month]  # números dos meses (1 a 12) fora da comparação
    atual: PeriodFile
    anterior: PreviousPeriodFile


class SeriesFile(FileModel):
    anos: Annotated[list[YearFile], Field(min_length=1)]
    recente: RecentFile | None


class DurationFile(FileModel):
    mediana_min: int
    parcela_acima_4h: float
    parcela_acima_24h: float


class WorstDayFile(FileModel):
    data: date
    parcela: float


class WorstDaysFile(FileModel):
    parcela: float
    dias: list[WorstDayFile]


class CharacterFile(FileModel):
    periodo: str
    duracao: DurationFile | None
    piores_dias: WorstDaysFile | None
    programadas: Number
    hora_inicio: HourShares | None
