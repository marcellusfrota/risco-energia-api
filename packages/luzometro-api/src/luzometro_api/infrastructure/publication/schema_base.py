"""Base e tipos comuns dos modelos do arquivo de publicação."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Number = float | None
Shares = Annotated[list[float], Field(min_length=1)]
MonthShares = Annotated[list[float], Field(min_length=12, max_length=12)]
MunicipalityCode = Annotated[str, Field(pattern=r"^[0-9]{7}$")]
DistributorCodes = Annotated[list[str], Field(min_length=1)]


class FileModel(BaseModel):
    """Campos a mais são ignorados, para o pipeline poder acrescentar informação sem derrubar
    a API; campo que falta ou com tipo errado invalida o arquivo inteiro."""

    model_config = ConfigDict(extra="ignore", frozen=True)
