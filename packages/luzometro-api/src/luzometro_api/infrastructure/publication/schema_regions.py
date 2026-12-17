"""Modelos do estado, dos municípios e dos circuitos no arquivo de publicação."""

from luzometro_api.infrastructure.publication.schema_base import (
    DistributorCodes,
    FileModel,
    MonthShares,
    MunicipalityCode,
    Number,
    Shares,
)


class SeasonEntryFile(FileModel):
    media: Number
    minimo: Number
    maximo: Number
    cenarios: dict[str, tuple[Number, Number, Number]] | None = None  # central, p10, p90
    faixa_el_nino: tuple[Number, Number] | None = None


class HighlightsFile(FileModel):
    mes_pico: int | None
    frac_quadra_chuvosa: Number  # nula em SP (sem quadra chuvosa)
    causa_principal: int | None


class CircuitFile(FileModel):
    codigo: str
    oculto: bool = False
    uc: int | None = None
    horas: Number = None
    interrupcoes: Number = None
    dias_relevantes: int | None = None
    chance_semana: Number = None
    chance_mes: Number = None


class MunicipalityFile(HighlightsFile):
    codigo: MunicipalityCode
    nome: str
    circuitos: int
    uc: int
    horas: Number
    interrupcoes: Number
    posicao: int
    chance_semana: Number
    chance_mes: Number
    meses: MonthShares
    causas: Shares
    lista_circuitos: list[CircuitFile]
    quadra: SeasonEntryFile | None
    distribuidoras: DistributorCodes


class BriefFile(FileModel):
    codigo: MunicipalityCode
    nome: str
    horas: Number


class StateFile(HighlightsFile):
    municipios: int
    circuitos: int
    uc: int
    horas: Number
    interrupcoes: Number
    horas_mediana_municipios: Number
    chance_semana: Number
    chance_mes: Number
    meses: MonthShares
    causas: Shares
    menos_horas: list[BriefFile]
    mais_horas: list[BriefFile]
    quadra: SeasonEntryFile | None
