"""Conferência da página da distribuidora: valores de expurgo, regras do CE e tamanhos."""

from pathlib import Path

import duckdb

from risco_energia_ce.product.distributors_report import (
    EXPURGO_DICTIONARY,
    expurgo_values,
    page_sizes,
    rule_comparison,
)
from tests.unit.modeling.test_region_inputs import AUDIT, TRECHOS, write
from tests.unit.product.trechos_fixture import write_trechos


def test_expurgo_values_by_layout(tmp_path: Path) -> None:
    # Antigo é ano < 2026 (código de 0 a 8); novo é o texto de 2026. Os arquivos se somam.
    con = duckdb.connect()
    old = write_trechos(
        con,
        tmp_path / "a.parquet",
        [
            {"inicio": "2025-03-01 10:00", "expurgo": "0"},
            {"inicio": "2025-03-02 10:00", "expurgo": "6"},
        ],
    )
    new = write_trechos(
        con,
        tmp_path / "b.parquet",
        [
            {"inicio": "2026-01-01 10:00", "expurgo": "Não houve Expurgo"},
            {"inicio": "2025-12-31 23:00", "expurgo": "0"},
            {"inicio": "2026-02-01 10:00", "expurgo": None},
        ],
    )
    assert expurgo_values(con, [old, new]) == [
        {"leiaute": "antigo", "valor": "0", "grupo": "sem_expurgo", "trechos": 2},
        {"leiaute": "antigo", "valor": "6", "grupo": "dia_critico", "trechos": 1},
        {"leiaute": "novo", "valor": None, "grupo": "outros", "trechos": 1},
        {"leiaute": "novo", "valor": "Não houve Expurgo", "grupo": "sem_expurgo", "trechos": 1},
    ]


def test_expurgo_dictionary_lists_codes_0_to_8() -> None:
    assert list(EXPURGO_DICTIONARY["codigos"]) == [str(c) for c in range(9)]
    assert EXPURGO_DICTIONARY["codigos"]["6"] == "Ocorridas em dia crítico"


def test_page_sizes() -> None:
    pub = {"dados": {"distribuidoras": [{"codigo": "x", "pagina": {"a": 1}}]}}
    assert page_sizes(pub) == {"x": len('{"a":1}')}


def test_page_sizes_count_utf8_bytes() -> None:
    pub = {"dados": {"distribuidoras": [{"codigo": "x", "pagina": {"a": "ã"}}]}}
    assert page_sizes(pub) == {"x": len('{"a":"ã"}'.encode())}


def test_rule_comparison_by_year(tmp_path: Path) -> None:
    # Junção auditada: t5 (2025) tem circuito único; rede: só o alimentador AL1 tem rede.
    con = duckdb.connect()
    trechos = write(con, TRECHOS, tmp_path / "t.parquet")
    audit = write(con, AUDIT, tmp_path / "j.parquet")
    geo = write(con, "SELECT * FROM (VALUES ('AL1')) v(CTMT)", tmp_path / "g.parquet")
    assert rule_comparison(con, trechos, audit, geo) == {
        "2025": {
            "juncao_auditada": {
                "lidos": 2,
                "quase_duplicados": 0,
                "sem_circuito_unico": 1,
                "mantidos": 1,
            },
            "circuitos_com_rede": {
                "lidos": 2,
                "quase_duplicados": 0,
                "sem_circuito_unico": 2,
                "mantidos": 0,
            },
        },
        "2026": {
            "juncao_auditada": {
                "lidos": 3,
                "quase_duplicados": 1,
                "sem_circuito_unico": 0,
                "mantidos": 2,
            },
            "circuitos_com_rede": {
                "lidos": 3,
                "quase_duplicados": 1,
                "sem_circuito_unico": 0,
                "mantidos": 2,
            },
        },
    }
