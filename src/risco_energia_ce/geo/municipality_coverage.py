"""Município dos circuitos e cobertura dos municípios do estado (Fase 2, §5, etapas 5 e 6).

O município de um circuito é o que mais aparece nos trechos dele em 2026, o único ano com
o código IBGE. Para a ficha, o circuito é o da BDGD, pela junção da Tarefa 7.

O acerto que vai ao gate (`acerto`/`acerto_den`) repete o método do Ceará
(`geo/granularity._municipality_evidence`): fração dos trechos de 2026 no município mais
frequente do próprio alimentador, com o código vazio contado como uma categoria.

Para a ficha, o município dominante ignora os trechos sem código: um código vazio não pode
virar o município do circuito. O acerto nessa versão sai à parte (`acerto_sem_nulos`).
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from risco_energia_ce.profiling.columns import parquet_relation, quote_ident

MUNICIPALITY_YEAR = 2026
COVERAGE_CLASSES = ("ficha_propria", "atendido_por_vizinhos", "sem_dados")


def dominant_municipalities(
    con: duckdb.DuckDBPyConnection,
    trechos: Path,
    year: int = MUNICIPALITY_YEAR,
    key: str = "alimentador",
) -> pd.DataFrame:
    """Uma linha por circuito: município dominante, trechos nele e trechos com código.

    `key` é a coluna do circuito. Para a ficha, use `ctmt_cod_id` sobre a tabela da junção
    (Tarefa 7): o código publicado nem sempre é o da BDGD (Enel SP: 'MAZ  0106' e 'MAZ0106').
    A coluna de saída se chama `alimentador` nos dois casos.
    """
    t, k = parquet_relation(trechos), quote_ident(key)
    return con.execute(
        f"""
        WITH c AS (
            SELECT {k} AS alimentador, municipio_ibge, count(*) AS n FROM {t}
            WHERE ano = {int(year)} AND {k} IS NOT NULL AND municipio_ibge IS NOT NULL
            GROUP BY 1, 2),
        r AS (
            SELECT *, row_number() OVER (
                       PARTITION BY alimentador ORDER BY n DESC, municipio_ibge) AS rk,
                   sum(n) OVER (PARTITION BY alimentador) AS n_tot
            FROM c)
        SELECT alimentador, municipio_ibge, n AS n_dom, CAST(n_tot AS BIGINT) AS n_tot
        FROM r WHERE rk = 1 ORDER BY alimentador
        """
    ).df()


def municipality_evidence(
    con: duckdb.DuckDBPyConnection, trechos: Path, ibge_prefix: str, year: int = MUNICIPALITY_YEAR
) -> dict[str, Any]:
    row = con.execute(
        f"""
        SELECT count(*),
               count(*) FILTER (WHERE regexp_full_match(municipio_ibge, '[0-9]{{7}}')),
               count(*) FILTER (WHERE regexp_full_match(municipio_ibge, '{ibge_prefix}[0-9]{{5}}'))
        FROM {parquet_relation(trechos)} WHERE ano = {int(year)}
        """
    ).fetchone()
    total, valid, in_state = (int(v) for v in row) if row else (0, 0, 0)
    # Método do Ceará: o código vazio é uma categoria como as outras.
    ce_style = con.execute(
        f"""
        WITH c AS (SELECT alimentador, municipio_ibge, count(*) n FROM {parquet_relation(trechos)}
                   WHERE ano = {int(year)} GROUP BY 1, 2),
             d AS (SELECT alimentador, max(n) n_dom, sum(n) n_tot FROM c GROUP BY 1)
        SELECT coalesce(sum(n_dom), 0), coalesce(sum(n_tot), 0) FROM d
        """
    ).fetchone()
    accuracy, accuracy_den = (int(v) for v in ce_style) if ce_style else (0, 0)
    dom = dominant_municipalities(con, trechos, year)
    mask = dom["municipio_ibge"].str.startswith(ibge_prefix)
    return {
        "ano": year,
        "trechos": total,
        "codigo_ibge_valido": valid,
        "codigo_ibge_do_estado": in_state,
        "alimentadores": len(dom),
        "alimentadores_no_estado": int(mask.sum()),
        "alimentadores_fora_do_estado": int((~mask).sum()),
        "acerto": accuracy,
        "acerto_den": accuracy_den,
        "acerto_sem_nulos": int(dom["n_dom"].sum()),
        "acerto_sem_nulos_den": int(dom["n_tot"].sum()),
        "acerto_no_estado": int(dom.loc[mask, "n_dom"].sum()),
        "acerto_no_estado_den": int(dom.loc[mask, "n_tot"].sum()),
    }


def circuit_table(
    dominant: pd.DataFrame, consumers: pd.DataFrame, shapes: pd.DataFrame, distributor: str
) -> pd.DataFrame:
    """Circuitos com rede na BDGD (como na ficha do Ceará), com UCs e município dominante."""
    df = shapes[["CTMT"]].rename(columns={"CTMT": "alimentador"})
    uc = consumers[["CTMT", "uc_total"]].rename(columns={"CTMT": "alimentador"})
    df = df.merge(uc, on="alimentador", how="left")
    df["uc_total"] = df["uc_total"].fillna(0).astype("int64")
    df = df.merge(dominant[["alimentador", "municipio_ibge"]], on="alimentador", how="left")
    df.insert(0, "distribuidora", distributor)
    return df.sort_values(["distribuidora", "alimentador"], ignore_index=True)


def served_municipalities(
    con: duckdb.DuckDBPyConnection,
    trechos_by_distributor: Mapping[str, Path],
    year: int = MUNICIPALITY_YEAR,
) -> pd.DataFrame:
    """Municípios com algum trecho de cada distribuidora no ano."""
    frames = []
    for slug, path in sorted(trechos_by_distributor.items()):
        df = con.execute(
            f"SELECT municipio_ibge, count(*) AS trechos FROM {parquet_relation(path)} "
            f"WHERE ano = {int(year)} AND municipio_ibge IS NOT NULL GROUP BY 1 ORDER BY 1"
        ).df()
        df.insert(0, "distribuidora", slug)
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def sheet_checks(circuits: pd.DataFrame, ibge_prefix: str, min_uc: int) -> dict[str, int]:
    """Circuitos que a ficha não aproveitaria, e as UCs dentro e fora do estado."""
    has_mun = circuits["municipio_ibge"].notna()
    in_state = circuits["municipio_ibge"].fillna("").str.startswith(ibge_prefix)
    uc = circuits["uc_total"]
    return {
        "circuitos_com_rede": len(circuits),
        "sem_municipio": int((~has_mun).sum()),
        "fora_do_estado": int((has_mun & ~in_state).sum()),
        "sem_uc": int((uc == 0).sum()),
        "abaixo_do_minimo": int(((uc > 0) & (uc < min_uc)).sum()),
        "uc_total": int(uc.sum()),
        "uc_no_estado": int(uc[in_state].sum()),
    }


def municipality_coverage(
    municipalities: Sequence[tuple[str, str]],
    circuits: pd.DataFrame,
    served: pd.DataFrame,
    min_uc: int,
) -> dict[str, Any]:
    """Classe de cada município do estado.

    - ficha_propria: dominante de circuitos que somam `min_uc` UCs ou mais (regra da ficha);
    - atendido_por_vizinhos: tem trechos de alguma distribuidora, mas não chega à ficha;
    - sem_dados: nenhum trecho das distribuidoras auditadas no ano (ex.: cooperativas).
    """
    with_uc = circuits[circuits["uc_total"] > 0]
    uc = with_uc.groupby("municipio_ibge")["uc_total"].sum()
    own = set(uc[uc >= min_uc].index)
    seen = set(served["municipio_ibge"])
    distributors = served.groupby("municipio_ibge")["distribuidora"].nunique()
    rows: list[dict[str, Any]] = []
    for code, name in municipalities:
        if code in own:
            cls = "ficha_propria"
        elif code in seen:
            cls = "atendido_por_vizinhos"
        else:
            cls = "sem_dados"
        rows.append(
            {
                "municipio_ibge": code,
                "nome": name,
                "classe": cls,
                "uc_total": int(uc.get(code, 0)),
                "distribuidoras": int(distributors.get(code, 0)),
            }
        )
    counts = Counter(r["classe"] for r in rows)
    return {
        "municipios": len(rows),
        "por_classe": {k: counts.get(k, 0) for k in COVERAGE_CLASSES},
        "divididos_entre_distribuidoras": sum(1 for r in rows if int(r["distribuidoras"]) >= 2),
        "lista": rows,
    }
