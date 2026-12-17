"""Resposta de /v1/states/{uf}/meta: a de /v1/meta, mais o estado, as distribuidoras com as notas
do teste final e os meses fora do período da ficha (D-054). O texto das notas fica no front."""

from datetime import date

from luzometro_api.presentation.schemas.base import ApiModel
from luzometro_api.presentation.schemas.meta import MetaResponse, SheetPeriodOut


class StateRefOut(ApiModel):
    code: str
    abbreviation: str
    name: str


class NoteOut(ApiModel):
    criterion: str
    value: float
    limit: float


class HorizonNotesOut(ApiModel):
    week: list[NoteOut]
    month: list[NoteOut]


class DistributorOut(ApiModel):
    code: str
    name: str
    notes: HorizonNotesOut


class StateSheetPeriodOut(SheetPeriodOut):
    months: int
    excluded_months: list[date]
    excluded_label: str | None


class StateMetaResponse(MetaResponse):
    sheet: StateSheetPeriodOut
    state: StateRefOut
    distributors: list[DistributorOut]
