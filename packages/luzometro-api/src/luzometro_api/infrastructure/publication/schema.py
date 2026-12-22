"""Modelos do arquivo de publicação de um estado (esquemas 2 e 3), com os nomes em pt-BR como o
pipeline grava. O esquema 3 é o 2 mais a `pagina` de cada distribuidora (D-056); a API aceita os
dois até os dois estados estarem no 3 em produção.

Contrato: desenhos `2026-12-05-v2-api-front-design.md` §4 e
`2026-12-16-fase2-sp-produto-design.md` §5.6 (fora do repositório). Um arquivo que não passa aqui
não substitui o anterior (ver `file_reader.py`). Desde a D-039 a vitrine não vem mais neste
arquivo (vem do banco); a chave `vitrine` de arquivos antigos é ignorada.
"""

from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from luzometro_api.infrastructure.publication.schema_base import FileModel, Number
from luzometro_api.infrastructure.publication.schema_regions import MunicipalityFile, StateFile
from luzometro_api.infrastructure.publication.schema_state import (
    DistributorFile,
    UfFile,
    WithoutSheetFile,
)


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
    meses: int  # meses dentro do período
    meses_fora: list[date]  # meses sem dado de alguma distribuidora, fora do período (D-051)
    meses_fora_rotulo: str | None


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
    uf: UfFile
    distribuidoras: Annotated[list[DistributorFile], Field(min_length=1)]
    sem_ficha: list[WithoutSheetFile]


class PublicationFile(FileModel):
    versao_esquema: Literal[2, 3]
    gerado_em: AwareDatetime
    dados: DataFile
