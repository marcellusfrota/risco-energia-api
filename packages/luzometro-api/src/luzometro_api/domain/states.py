"""Estados do produto (D-054): a sigla de cada um e o prefixo do IBGE dos seus municípios."""

from dataclasses import dataclass
from types import MappingProxyType

# Os dois primeiros dígitos do código de município do IBGE são o código da UF.
IBGE_PREFIXES = MappingProxyType({"ce": "23", "sp": "35"})
SUPPORTED_STATES: tuple[str, ...] = tuple(IBGE_PREFIXES)
# As rotas antigas (/v1/meta, /v1/state, /v1/municipalities) respondem com o Ceará até o front
# novo entrar no ar (D-054).
LEGACY_STATE = "ce"


@dataclass(frozen=True)
class StateInfo:
    code: str  # sigla em minúsculas, como nas rotas e nos nomes dos arquivos
    abbreviation: str  # sigla como se escreve: "CE", "SP"
    name: str


def state_of_municipality(code: str) -> str | None:
    """Estado do município pelo prefixo do código do IBGE; None fora dos estados do produto."""
    return next((s for s, prefix in IBGE_PREFIXES.items() if code.startswith(prefix)), None)
