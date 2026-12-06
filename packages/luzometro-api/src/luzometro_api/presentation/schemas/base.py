"""Base dos esquemas de resposta: nomes em camelCase e leitura direta das entidades."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    """Os campos têm os mesmos nomes das entidades do domínio, então `model_validate(entidade)`
    basta; a saída sai em camelCase (`model_dump_json(by_alias=True)`)."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
        from_attributes=True,
        frozen=True,
    )
