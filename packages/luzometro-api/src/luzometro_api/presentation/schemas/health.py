"""Resposta de /v1/health: a situação do arquivo de cada estado (D-054)."""

from datetime import date, datetime
from typing import Literal

from luzometro_api.presentation.schemas.base import ApiModel


class StateHealthOut(ApiModel):
    state: str
    status: Literal["ok", "unavailable"]
    version: str | None
    generated_at: datetime | None
    data_until: date | None


class HealthResponse(ApiModel):
    status: Literal["ok", "degraded", "unavailable"]
    states: list[StateHealthOut]
