"""Estado, distribuidoras e cidades sem ficha no arquivo de publicação (esquemas 2 e 3, D-054 e
D-056). No esquema 3, cada distribuidora traz a `pagina`."""

from typing import Annotated

from pydantic import Field

from luzometro_api.infrastructure.publication.schema_base import (
    FileModel,
    MunicipalityCode,
    ReasonFile,
)
from luzometro_api.infrastructure.publication.schema_distributor import DistributorPageFile


class UfFile(FileModel):
    sigla: Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
    nome: str


class NoteFile(FileModel):
    criterio: str
    valor: float
    limite: float


class NotesFile(FileModel):
    semana: list[NoteFile]
    mes: list[NoteFile]


class DistributorFile(FileModel):
    codigo: str
    nome: str
    notas: NotesFile
    pagina: DistributorPageFile | None = None  # obrigatória no esquema 3 (ver `mapper_distributor`)


class WithoutSheetFile(FileModel):
    codigo: MunicipalityCode
    nome: str
    distribuidoras: list[str]  # vazia quando a cidade não tem nenhum registro no ano
    motivo: ReasonFile
