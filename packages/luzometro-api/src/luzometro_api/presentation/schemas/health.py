"""Resposta de /v1/health."""

from datetime import date, datetime
from typing import Literal

from luzometro_api.presentation.schemas.base import ApiModel


class HealthResponse(ApiModel):
    status: Literal["ok", "unavailable"]
    version: str | None
    generated_at: datetime | None
    data_until: date | None
