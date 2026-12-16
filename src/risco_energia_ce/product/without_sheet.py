"""Cidades do estado sem ficha própria e o motivo (D-054 §5.6, opção A do usuário).

O motivo sai da mesma medida da D-049 no ano dela (`geo/municipality_localizable.py`):
- `atendida_por_vizinhos`: passa no teste, mas não é dona de circuitos com 50 consumidores
  ou mais; os números entram nas fichas das vizinhas e na do estado;
- `dados_incompletos`: não passa no teste (trechos que não chegam a um circuito);
- `sem_registros`: nenhum trecho no ano (em SP, Holambra).
"""

import json
from collections.abc import Mapping, Set
from pathlib import Path
from typing import Any

import pandas as pd

from risco_energia_ce.errors import DataSchemaError

REASONS = ("atendida_por_vizinhos", "dados_incompletos", "sem_registros")


def ibge_names(path: Path) -> dict[str, str]:
    """Código IBGE → nome, do arquivo de municípios do IBGE baixado na auditoria."""
    return {str(m["id"]): str(m["nome"]) for m in json.loads(path.read_text(encoding="utf-8"))}


def without_sheet(
    names: Mapping[str, str], with_sheet: Set[str], localizable: pd.DataFrame
) -> list[dict[str, Any]]:
    """Municípios de `names` fora de `with_sheet`, com distribuidoras e motivo, pelo código.

    `localizable`: o quadro de `localizable_by_municipality` (ou a lista `municipios` do
    relatório da D-049), com `municipio_ibge`, `trechos`, `passa` e `distribuidoras`.
    """
    unknown = sorted(set(with_sheet) - set(names))
    if unknown:
        raise DataSchemaError(f"Fichas de municípios fora da lista do IBGE: {unknown}")
    by_code = {str(r.municipio_ibge): r for r in localizable.itertuples(index=False)}
    out: list[dict[str, Any]] = []
    for code in sorted(set(names) - set(with_sheet)):
        row = by_code.get(code)
        if row is None or int(row.trechos) == 0:
            reason, distributors = REASONS[2], []
        else:
            reason = REASONS[0] if bool(row.passa) else REASONS[1]
            distributors = sorted(str(row.distribuidoras).split(","))
        out.append(
            {"codigo": code, "nome": names[code], "distribuidoras": distributors, "motivo": reason}
        )
    return out
