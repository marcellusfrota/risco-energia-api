"""Estado, distribuidoras e cidades sem ficha no arquivo de publicação (esquema 2, D-054)."""

from typing import Annotated, Literal

from pydantic import Field

from luzometro_api.infrastructure.publication.schema_base import FileModel, MunicipalityCode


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


class WithoutSheetFile(FileModel):
    codigo: MunicipalityCode
    nome: str
    distribuidoras: list[str]  # vazia quando a cidade não tem nenhum registro no ano
    motivo: Literal["atendida_por_vizinhos", "dados_incompletos", "sem_registros"]
