"""Trechos localizáveis por município: o limiar de 99% do Ceará medido na unidade publicada.

Critério do gate SP-0 (D-049). No Ceará, os 99% foram medidos na distribuidora inteira. A
ficha de um município junta os circuitos cujo município dominante é ele, e um trecho sem
circuito fica fora de todas as fichas. Por isso a mesma conta é feita aqui por município, com
o código IBGE do próprio trecho, somando as distribuidoras. Em SP esse código só existe a
partir de 2026: o arquivo de 2025 não traz o campo.

Em SP a conta usa os trechos sem os quase-duplicados (D-057), a mesma base do modelo e da
ficha (D-046). No Ceará, onde a D-046 não se aplica, entram todos os trechos.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from risco_energia_ce.geo.granularity import REPRESENTABLE_MIN
from risco_energia_ce.geo.municipality_coverage import MUNICIPALITY_YEAR
from risco_energia_ce.matching.feeder_join import STATUS_MATCH_NO_GEOMETRY, UNAMBIGUOUS
from risco_energia_ce.modeling.region_inputs import unique_trechos_sql
from risco_energia_ce.profiling.columns import parquet_relation, quote_literal

OWN_SHEET = "ficha_propria"


def localizable_by_municipality(
    con: duckdb.DuckDBPyConnection,
    join_audits: Mapping[str, Path],
    ibge_prefix: str,
    year: int = MUNICIPALITY_YEAR,
    threshold: float = REPRESENTABLE_MIN,
    trechos: Mapping[str, Path] | None = None,
) -> pd.DataFrame:
    """Uma linha por município do estado com trechos no ano, somando as distribuidoras.

    Mesmas fórmulas do Ceará (`validation/region_gate.localizable_shares`): localizável é o
    trecho com um único circuito; com geometria, o que não caiu num circuito sem rede. Trechos
    sem código IBGE ou de outro estado ficam de fora. Com `trechos` (os normalizados de cada
    distribuidora), só contam os trechos sem quase-duplicados (D-057); sem eles, todos.
    """
    if not join_audits:
        raise ValueError("Nenhuma tabela de junção informada.")
    if trechos is not None and (missing := sorted(set(join_audits) - set(trechos))):
        raise ValueError(f"Faltam os trechos de: {', '.join(missing)}.")

    def part(slug: str, path: Path) -> str:
        sql = (
            f"SELECT {quote_literal(slug)} AS distribuidora, "
            f"CAST(municipio_ibge AS VARCHAR) AS municipio_ibge, status "
            f"FROM {parquet_relation(path)} WHERE ano = {int(year)}"
        )
        if trechos is None:
            return sql
        unique = unique_trechos_sql(con, trechos[slug], year)
        return f"{sql} AND trecho_id IN (SELECT trecho_id FROM ({unique}))"

    parts = " UNION ALL ".join(part(slug, path) for slug, path in sorted(join_audits.items()))
    table = con.execute(
        f"""
        SELECT municipio_ibge,
               count(*) AS trechos,
               count(*) FILTER (WHERE status IN {UNAMBIGUOUS}) AS localizaveis,
               count(*) FILTER (WHERE status = '{STATUS_MATCH_NO_GEOMETRY}') AS sem_geometria,
               string_agg(DISTINCT distribuidora, ',' ORDER BY distribuidora) AS distribuidoras
        FROM ({parts})
        WHERE municipio_ibge LIKE {quote_literal(ibge_prefix + "%")}
        GROUP BY municipio_ibge
        ORDER BY municipio_ibge
        """
    ).df()
    table["parcela_localizavel"] = table["localizaveis"] / table["trechos"]
    table["parcela_com_geometria"] = 1 - table["sem_geometria"] / table["trechos"]
    table["passa"] = (table["parcela_localizavel"] >= threshold) & (
        table["parcela_com_geometria"] >= threshold
    )
    return table


def localizable_summary(
    table: pd.DataFrame,
    coverage: Sequence[Mapping[str, Any]],
    capital_ibge: str,
) -> dict[str, Any]:
    """Quantos municípios com ficha própria passam, com os consumidores, a capital e as faltas.

    `coverage` é a lista da cobertura (`geo/municipality_coverage`): código, nome, classe e
    consumidores de cada município do estado.
    """
    rows = {str(r["municipio_ibge"]): r for r in table.to_dict(orient="records")}
    own = [c for c in coverage if c["classe"] == OWN_SHEET]
    passing = [c for c in own if rows.get(str(c["municipio_ibge"]), {}).get("passa", False)]
    no_trechos = [c for c in own if str(c["municipio_ibge"]) not in rows]
    failing = sorted(
        (
            {
                "municipio_ibge": str(c["municipio_ibge"]),
                "nome": c["nome"],
                "uc_total": int(c["uc_total"]),
                "trechos": int(rows[str(c["municipio_ibge"])]["trechos"]),
                "parcela_localizavel": float(rows[str(c["municipio_ibge"])]["parcela_localizavel"]),
            }
            for c in own
            if str(c["municipio_ibge"]) in rows and not rows[str(c["municipio_ibge"])]["passa"]
        ),
        key=lambda r: (-r["uc_total"], r["municipio_ibge"]),
    )
    capital = rows.get(capital_ibge)
    by_distributor: dict[str, dict[str, int]] = {}
    for r in rows.values():
        for slug in str(r["distribuidoras"]).split(","):
            entry = by_distributor.setdefault(slug, {"municipios": 0, "passam": 0})
            entry["municipios"] += 1
            entry["passam"] += int(bool(r["passa"]))
    return {
        "ficha_propria": {
            "municipios": len(own),
            "passam": len(passing),
            "sem_trechos_no_ano": len(no_trechos),
            "uc_total": sum(int(c["uc_total"]) for c in own),
            "uc_que_passam": sum(int(c["uc_total"]) for c in passing),
        },
        "capital": {
            "municipio_ibge": capital_ibge,
            "trechos": int(capital["trechos"]) if capital else 0,
            "parcela_localizavel": float(capital["parcela_localizavel"]) if capital else None,
            "passa": bool(capital["passa"]) if capital else False,
        },
        "por_distribuidora": dict(sorted(by_distributor.items())),
        "abaixo_do_limiar": failing,
    }
