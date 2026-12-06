"""Modelos do arquivo de publicação, com os nomes em pt-BR como o pipeline grava.

Contrato: desenho `2026-12-05-v2-api-front-design.md` §4 (fora do repositório). Um arquivo que não
passa aqui não substitui o anterior (ver `file_reader.py`). Desde a D-039 a vitrine não vem
mais neste arquivo (vem do banco); a chave `vitrine` de arquivos antigos é ignorada.
"""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime

from luzometro_api.infrastructure.publication.schema_base import FileModel, Number
from luzometro_api.infrastructure.publication.schema_regions import MunicipalityFile, StateFile


class CalibrationFile(FileModel):
    prevista: float
    observada: float


class FinalTestFile(FileModel):
    rotulo: str
    semana: CalibrationFile
    mes: CalibrationFile


class ForecastFile(FileModel):
    hoje: date
    hoje_rotulo: str
    semana_inicio: date
    semana_rotulo: str
    mes_inicio: date
    mes_rotulo: str
    dados_ate: date
    dados_ate_rotulo: str
    ajuste_ate_rotulo: str
    teste_final: FinalTestFile | None = None


class SheetFile(FileModel):
    inicio: date
    fim_exclusivo: date
    rotulo: str
    retido_rotulo: str | None = None


class ProfileFile(FileModel):
    anos: int
    rotulo: str


class CauseTextFile(FileModel):
    nome: str
    exemplos: str
    origem: str


class ScenarioFile(FileModel):
    id: str
    nome: str
    chuva: Number
    temperatura: Number
    extrapolacao: bool
    mecanismos: dict[str, Number]


class SeasonMetaFile(FileModel):
    ano: int
    referencia: tuple[int, int]
    usar_clima: bool
    quadras_el_nino: int
    primeiro_ano_el_nino: int
    faixa_chuva_referencia: tuple[Number, Number]
    cenarios: list[ScenarioFile]


class DataFile(FileModel):
    gerado_em_rotulo: str
    previsao: ForecastFile
    ficha: SheetFile
    perfil_meses: ProfileFile
    uc_minimo_circuito: int
    nomes_causas: list[str]
    textos_causas: list[CauseTextFile]
    quadra: SeasonMetaFile | None
    estado: StateFile
    municipios: list[MunicipalityFile]


class PublicationFile(FileModel):
    versao_esquema: Literal[1]
    gerado_em: AwareDatetime
    dados: DataFile
