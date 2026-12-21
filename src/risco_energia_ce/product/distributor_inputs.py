"""Agregados da página da distribuidora (D-056, desenho da Fase 3 §4 e §6).

Os itens 1 a 6 da página usam todos os trechos da distribuidora, também os que não chegam a
um circuito único, sem os quase-duplicados (D-046). Dois agregados guardam o que eles pedem:

- horas: horas-consumidor e afetados por hora de início, classe e grupo de expurgo;
- durações: afetados das não programadas por mês e minuto de duração (teto do minuto, para
  que "passou de 240 min" seja exato).

Os grupos de expurgo valem para os dois leiautes: o código de 0 a 8 até 2025
(`IdeMotivoInterrupcao`; tabela no dicionário oficial "dados até dez/2025", versão 1.0 de
11-10-2022, onde o campo se chama `IdeMotivoExpurgo`) e o texto de 2026 (`DscMotivoExpurgo`).
Um motivo que nenhum grupo espera vai para "outros" com um aviso no registro.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.config import DISTRIBUTOR_SERIES_FIRST_YEAR
from risco_energia_ce.modeling.region_inputs import unique_trechos_sql
from risco_energia_ce.normalization.trechos import CLASS_UNPLANNED
from risco_energia_ce.product.reliability import months_filter
from risco_energia_ce.profiling.columns import parquet_relation, quote_literal

logger = logging.getLogger(__name__)

EXPURGO_GROUPS: tuple[str, ...] = (
    "sem_expurgo",
    "dia_critico",
    "emergencia",
    "origem_externa",
    "outros",
)

# Grupo → código do leiaute antigo e textos de 2026, em minúsculas e sem acentos. A ISE
# aparece em 2026 por CHI e por decreto (CPFL Santa Cruz); as duas são o código 3.
_EXPURGO_VALUES: dict[str, tuple[str, ...]] = {
    "sem_expurgo": ("0", "nao houve expurgo"),
    "dia_critico": ("6", "interrupcao ocorrida em dia critico"),
    "emergencia": (
        "3",
        "interrupcao em situacao de emergencia (ise) por meio de chi",
        "interrupcao em situacao de emergencia (ise) por meio de decreto",
    ),
    "origem_externa": ("8", "interrupcao de origem externa ao sistema de distribuicao"),
}
OTHER_EXPURGO = "outros"
# Motivos que são "outros" de propósito: os códigos 1, 2, 4, 5 e 7 do leiaute antigo e os três
# textos de 2026 vistos até o retrato de 2026-12-14 (`reports/f3_distribuidoras.json`). Um valor
# fora daqui e do mapa também vai para "outros", mas com aviso: a ISE por decreto chegou assim
# e só apareceu no relatório.
_OTHER_EXPURGO_VALUES: tuple[str, ...] = (
    "1",
    "2",
    "4",
    "5",
    "7",
    "falha nas instalacoes da unidade consumidora sem afetar terceiros",
    "obras de interesse exclusivo do usuario",
    "suspensao por inadimplemento do consumidor",
)

# Colunas que os agregados leem dos trechos.
_COLUMNS = "inicio, classe, afetados, duracao_min, expurgo"


@dataclass(frozen=True)
class Window:
    """Período [start, end) sem os meses de `excluded`."""

    start: date
    end: date
    excluded: tuple[date, ...] = ()

    def where(self, column: str) -> str:
        """Condição SQL sobre uma coluna de data ou de data e hora."""
        return (
            f"{column} >= DATE '{self.start.isoformat()}' "
            f"AND {column} < DATE '{self.end.isoformat()}'"
            f"{months_filter(column, self.excluded)}"
        )


def window_from_ficha(ficha: Mapping[str, Any]) -> Window:
    """O período da ficha publicada (`dados.ficha`) como janela."""
    return Window(
        date.fromisoformat(str(ficha["inicio"])),
        date.fromisoformat(str(ficha["fim_exclusivo"])),
        tuple(sorted(date.fromisoformat(str(m)) for m in ficha.get("meses_fora") or ())),
    )


def _folded(column: str) -> str:
    return f"strip_accents(lower(trim(CAST({column} AS VARCHAR))))"


def expurgo_group_sql(column: str) -> str:
    """`CASE` que leva o motivo de expurgo (código ou texto) ao grupo da página."""
    folded = _folded(column)
    whens = " ".join(
        f"WHEN {folded} IN ({', '.join(quote_literal(v) for v in values)}) "
        f"THEN {quote_literal(group)}"
        for group, values in _EXPURGO_VALUES.items()
    )
    return f"CASE {whens} ELSE {quote_literal(OTHER_EXPURGO)} END"


def unknown_expurgo_values(
    con: duckdb.DuckDBPyConnection, trechos: Sequence[Path]
) -> list[tuple[str | None, int]]:
    """Motivos de expurgo desde 2018 que nenhum grupo espera, com o número de trechos.

    Conta os trechos lidos, sem tirar os quase-duplicados: a pergunta é que valores existem.
    """
    known = [v for values in _EXPURGO_VALUES.values() for v in values]
    known += _OTHER_EXPURGO_VALUES
    first = date(DISTRIBUTOR_SERIES_FIRST_YEAR, 1, 1).isoformat()
    source = " UNION ALL ".join(
        f"SELECT inicio, expurgo FROM {parquet_relation(p)}" for p in trechos
    )
    folded = _folded("expurgo")
    rows = con.execute(
        f"SELECT CAST(expurgo AS VARCHAR) AS valor, CAST(count(*) AS BIGINT) AS trechos "
        f"FROM ({source}) WHERE inicio >= DATE '{first}' "
        f"AND ({folded} IS NULL OR {folded} NOT IN ({', '.join(quote_literal(v) for v in known)})) "
        f"GROUP BY ALL ORDER BY trechos DESC, valor NULLS LAST"
    ).fetchall()
    return [(row[0], int(row[1])) for row in rows]


def _warn_unknown_expurgo(con: duckdb.DuckDBPyConnection, trechos: Sequence[Path]) -> None:
    unknown = unknown_expurgo_values(con, trechos)
    if unknown:
        logger.warning(
            "distributor.expurgo_unknown files=%s values=%s",
            ",".join(p.name for p in trechos),
            unknown,
        )


def unique_trechos_union_sql(con: duckdb.DuckDBPyConnection, trechos: Sequence[Path]) -> str:
    """Trechos únicos de vários arquivos, só com as colunas dos agregados, desde 2018.

    A regra dos quase-duplicados roda por arquivo: duas cópias do mesmo trecho têm o mesmo
    `inicio`, logo o mesmo ano e o mesmo arquivo (histórico e recente se dividem por ano).
    """
    if not trechos:
        raise ValueError("Nenhum arquivo de trechos informado.")
    first = date(DISTRIBUTOR_SERIES_FIRST_YEAR, 1, 1).isoformat()
    return " UNION ALL ".join(
        f"SELECT {_COLUMNS} FROM ({unique_trechos_sql(con, p)}) WHERE inicio >= DATE '{first}'"
        for p in trechos
    )


def hours_sql(source: str) -> str:
    """Horas-consumidor, afetados e trechos por hora de início, classe e grupo de expurgo."""
    return f"""
    SELECT date_trunc('hour', inicio) AS hora, classe, {expurgo_group_sql("expurgo")} AS expurgo,
           CAST(sum(afetados) AS BIGINT) AS afetados,
           sum(afetados * duracao_min) / 60.0 AS uc_horas,
           CAST(count(*) AS BIGINT) AS trechos
    FROM ({source})
    WHERE inicio IS NOT NULL
    GROUP BY ALL
    ORDER BY ALL
    """


def durations_sql(source: str) -> str:
    """Afetados das não programadas por mês e minuto de duração (teto do minuto)."""
    return f"""
    SELECT CAST(date_trunc('month', inicio) AS DATE) AS mes,
           CAST(ceil(duracao_min) AS INTEGER) AS duracao_teto_min,
           CAST(sum(afetados) AS BIGINT) AS afetados
    FROM ({source})
    WHERE classe = '{CLASS_UNPLANNED}' AND inicio IS NOT NULL
          AND duracao_min IS NOT NULL AND afetados > 0
    GROUP BY ALL
    ORDER BY ALL
    """


def _count(con: duckdb.DuckDBPyConnection, relation: str) -> int:
    row = con.execute(f"SELECT count(*) FROM {relation}").fetchone()
    return int(row[0]) if row else 0


def write_aggregates(
    con: duckdb.DuckDBPyConnection, trechos: Sequence[Path], hours_out: Path, durations_out: Path
) -> dict[str, int]:
    """Grava os dois agregados em Parquet; devolve as linhas de cada um."""
    source = unique_trechos_union_sql(con, trechos)
    _warn_unknown_expurgo(con, trechos)
    for sql, out in ((hours_sql(source), hours_out), (durations_sql(source), durations_out)):
        out.parent.mkdir(parents=True, exist_ok=True)
        con.execute(f"COPY ({sql}) TO {quote_literal(out.as_posix())} (FORMAT parquet)")
    return {
        "horas": _count(con, f"read_parquet({quote_literal(hours_out.as_posix())})"),
        "duracoes": _count(con, f"read_parquet({quote_literal(durations_out.as_posix())})"),
    }


def materialize_aggregates(
    con: duckdb.DuckDBPyConnection, trechos: Sequence[Path], prefix: str
) -> tuple[str, str]:
    """Os dois agregados como tabelas temporárias; devolve os nomes (horas, durações)."""
    source = unique_trechos_union_sql(con, trechos)
    _warn_unknown_expurgo(con, trechos)
    hours, durations = f"{prefix}_horas", f"{prefix}_duracoes"
    con.execute(f"CREATE OR REPLACE TEMP TABLE {hours} AS {hours_sql(source)}")
    con.execute(f"CREATE OR REPLACE TEMP TABLE {durations} AS {durations_sql(source)}")
    return hours, durations
