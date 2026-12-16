"""Chave de circuito num estado com várias distribuidoras (D-054).

Em SP, 13 códigos de circuito se repetem entre distribuidoras (ex.: `MAI21` na CPFL
Piratininga e na Elektro; medido em 2026-12-16). Por dentro, a chave é
`<distribuidora>|<código>`; na publicação, cada circuito leva os dois campos separados.
"""

from typing import Any

SEPARATOR = "|"


def qualify(slug: str, code: str) -> str:
    """Chave interna `<distribuidora>|<código>`."""
    return f"{slug}{SEPARATOR}{code}"


def split_key(key: str) -> tuple[str, str]:
    """(distribuidora, código) de uma chave interna; sem distribuidora, `ValueError`."""
    slug, sep, code = key.partition(SEPARATOR)
    if not sep or not slug or not code:
        raise ValueError(f"Chave de circuito sem distribuidora: {key!r}")
    return slug, code


def split_circuit_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Linhas de circuito da ficha com `codigo` da BDGD e `distribuidora` separados."""
    out = []
    for row in rows:
        slug, code = split_key(str(row["codigo"]))
        out.append({**row, "codigo": code, "distribuidora": slug})
    return out
