"""Página de uma distribuidora no arquivo de publicação (esquema 3, D-056): cabeçalho, cidades,
qualidade dos dados e conferência do modelo, com os nomes que o pipeline grava. A série e o
caráter estão em `schema_distributor_series.py`."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field

from luzometro_api.infrastructure.publication.schema_base import (
    FileModel,
    MunicipalityCode,
    Number,
    ReasonFile,
)
from luzometro_api.infrastructure.publication.schema_distributor_series import (
    CharacterFile,
    SeriesFile,
)

PublishedMonth = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}$")]


class HeaderFile(FileModel):
    circuitos: int
    consumidores: int
    cidades_com_ficha: int
    cidades_sem_ficha: int
    cidades_divididas: int


class CityLineFile(FileModel):
    """Uma cidade com ficha. A oculta (poucos consumidores) traz só o código e a divisão."""

    codigo: MunicipalityCode
    dividida: bool
    oculto: bool = False
    horas: Number = None
    razao: Number = None
    faixa: Literal["abaixo", "perto", "acima"] | None = None


class PageWithoutSheetFile(FileModel):
    codigo: MunicipalityCode
    motivo: ReasonFile


class CitiesFile(FileModel):
    media_horas: Number
    linhas: list[CityLineFile]
    sem_ficha: list[PageWithoutSheetFile]


class YearQualityFile(FileModel):
    ano: int
    lidos: int
    quase_duplicados: int
    sem_circuito_unico: int
    mantidos: int
    causas_sem_grupo: int | None
    codigos_repetidos: int | None


class MunicipalityHitFile(FileModel):
    ano: int
    acertos: int
    total: int


class DataQualityFile(FileModel):
    dados_ate: date
    retrato: date | None
    ultimo_mes_publicado: PublishedMonth | None
    atraso_dias: int | None
    meses_sem_dado: list[date]
    por_ano: list[YearQualityFile]
    acerto_municipio: MunicipalityHitFile | None


class CriterionFile(FileModel):
    criterio: str
    valor: float
    limite: float
    dentro: bool


class HorizonModelFile(FileModel):
    modelo: str
    criterios: list[CriterionFile]


class ModelFile(FileModel):
    semana: HorizonModelFile
    mes: HorizonModelFile


class DistributorPageFile(FileModel):
    cabecalho: HeaderFile
    serie: SeriesFile
    carater: CharacterFile
    cidades: CitiesFile
    dados: DataQualityFile
    modelo: ModelFile
