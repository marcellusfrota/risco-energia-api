"""Junção trecho × circuito: match exato, só após normalização, ausente, sem geometria,
ambíguo (normalização que colapsa dois códigos) e não multiplicação de linhas."""

from pathlib import Path

import duckdb
import pytest

from risco_energia_ce.matching.feeder_join import (
    NAME_RULE,
    PUNCTUATION_RULE,
    RULES,
    SP_RULES,
    SPACELESS_RULE,
    JoinRule,
    build_join_audit,
    join_metrics,
)
from risco_energia_ce.profiling.columns import parquet_relation, quote_literal

TRECHOS = [
    # trecho_id, evento_id, ano, classe, alimentador, conjunto, municipio, inicio, afetados, causa
    (
        "2025:A#001",
        "2025:A",
        2025,
        "nao_programada",
        "ACA01C1",
        "100",
        None,
        "2025-01-01 10:00",
        10,
        "Vento",
    ),
    (
        "2025:A#002",
        "2025:A",
        2025,
        "nao_programada",
        "ACP01C1",
        "100",
        None,
        "2025-01-01 10:05",
        5,
        "Vento",
    ),
    (
        "2025:B#001",
        "2025:B",
        2025,
        "programada",
        " aca01c2 ",
        "100",
        None,
        "2025-02-01 08:00",
        1,
        "Manut",
    ),
    (
        "2026:C_01",
        "2026:C",
        2026,
        "nao_programada",
        "NOV01C1",
        "200",
        "2304400",
        "2026-03-01 09:00",
        3,
        "Vento",
    ),
    (
        "2026:D_01",
        "2026:D",
        2026,
        "nao_programada",
        "SEM01C1",
        "200",
        "2304400",
        "2026-03-02 09:00",
        7,
        "Vento",
    ),
    (
        "2026:E_01",
        "2026:E",
        2026,
        "nao_programada",
        "DUP01C1",
        "300",
        "2304400",
        "2026-03-03 09:00",
        2,
        "Vento",
    ),
    (
        "2026:F_01",
        "2026:F",
        2026,
        "nao_programada",
        "ACA01C1",
        "999",
        "2304400",
        "2026-03-04 09:00",
        4,
        "Vento",
    ),
]
CIRCUITS = [
    # COD_ID, n_segmentos, conjunto
    ("ACA01C1", 10, "100"),
    ("ACA01C2", 5, "100"),
    ("ACP01C1", 8, "100"),
    ("SEM01C1", 0, None),
    # Dois códigos que só se distinguem pela caixa: normalização gera ambiguidade.
    ("dup01c1", 3, "300"),
    ("DUP01c1", 3, "300"),
]


@pytest.fixture
def paths(tmp_path: Path) -> tuple[Path, Path]:
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t (trecho_id VARCHAR, evento_id VARCHAR, ano INTEGER, classe VARCHAR, "
        "alimentador VARCHAR, conjunto VARCHAR, municipio_ibge VARCHAR, inicio TIMESTAMP, "
        "afetados BIGINT, causa_grupo VARCHAR)"
    )
    con.executemany("INSERT INTO t VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", TRECHOS)
    con.execute("CREATE TABLE c (COD_ID VARCHAR, n_segmentos BIGINT, conjunto VARCHAR)")
    con.executemany("INSERT INTO c VALUES (?, ?, ?)", CIRCUITS)
    trechos, circuits = tmp_path / "t.parquet", tmp_path / "c.parquet"
    con.execute(f"COPY t TO {quote_literal(trechos.as_posix())} (FORMAT parquet)")
    con.execute(f"COPY c TO {quote_literal(circuits.as_posix())} (FORMAT parquet)")
    return trechos, circuits


def test_join_audit_statuses_and_rules(tmp_path: Path, paths: tuple[Path, Path]) -> None:
    trechos, circuits = paths
    audit = tmp_path / "audit.parquet"
    per_rule = build_join_audit(duckdb.connect(), trechos, circuits, audit, 2025)

    rows = {
        r[0]: r[1:]
        for r in duckdb.connect()
        .execute(
            "SELECT trecho_id, status, regra, n_candidatos, ctmt_cod_id, conjunto_confere, "
            f"bdgd_anterior_ao_evento FROM {parquet_relation(audit)}"
        )
        .fetchall()
    }
    assert len(rows) == len(TRECHOS)  # a junção não multiplica linhas
    assert rows["2025:A#001"][:4] == ("match", "R1_exata", 1, "ACA01C1")
    assert rows["2025:B#001"][:4] == ("match", "R2_caixa_espacos", 1, "ACA01C2")
    assert rows["2026:C_01"][:3] == ("sem_match", None, 0)
    assert rows["2026:D_01"][0] == "match_sem_geometria"
    assert rows["2026:E_01"][:3] == ("ambiguo", "R2_caixa_espacos", 2)
    assert rows["2026:F_01"][4] is False  # conjunto diverge
    assert rows["2025:A#001"][4] is True
    assert rows["2026:F_01"][5] is True and rows["2025:A#001"][5] is False
    assert per_rule["R1_exata"] == {"alimentadores": 3, "trechos": 4}
    assert per_rule["R2_caixa_espacos"] == {"alimentadores": 2, "trechos": 2}


def test_join_metrics_numerators_and_denominators(tmp_path: Path, paths: tuple[Path, Path]) -> None:
    trechos, circuits = paths
    audit = tmp_path / "audit.parquet"
    build_join_audit(duckdb.connect(), trechos, circuits, audit, 2025)
    m = join_metrics(audit)

    r = m["total"]["registros"]
    assert r["elegiveis"] == 7
    assert r["match_inequivoco"] == 5  # 4 match + 1 sem geometria
    assert (r["ambiguos"], r["sem_match"], r["geometria_ausente"]) == (1, 1, 1)
    assert r["elegiveis"] == r["match_inequivoco"] + r["ambiguos"] + r["sem_match"]
    assert r["bdgd_anterior_ao_evento"] == 4
    assert (r["conjunto_confere"], r["conjunto_comparavel"]) == (3, 4)

    e = m["total"]["eventos"]
    assert (e["elegiveis"], e["match_inequivoco"], e["sem_match"]) == (6, 4, 2)
    assert m["2025"]["registros"]["match_rate_records"] == 1.0
    assert m["amostras"]["alimentadores_sem_match"] == [
        {"alimentador": "NOV01C1", "ano": 2026, "trechos": 1}
    ]


def test_name_rule_is_opt_in_and_only_catches_what_is_left(tmp_path: Path) -> None:
    # Energisa Sul-Sudeste: COD_ID numérico; até 2025 as interrupções trazem o NOME do CTMT.
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t AS SELECT * FROM (VALUES "
        "('2025:1#001', '2025:1', 2025, 'nao_programada', 'SENADOR2', '1', NULL, "
        "TIMESTAMP '2025-01-01 10:00', 5, 'Vento'), "
        "('2026:2', '2026:2', 2026, 'nao_programada', '408001', '1', NULL, "
        "TIMESTAMP '2026-01-01 10:00', 5, 'Vento')) "
        "x(trecho_id, evento_id, ano, classe, alimentador, conjunto, municipio_ibge, inicio, "
        "afetados, causa_grupo)"
    )
    con.execute(
        "CREATE TABLE c AS SELECT * FROM (VALUES ('408000', 'SENADOR2', 4, '1'), "
        "('408001', '408000', 2, '1')) x(COD_ID, NOME, n_segmentos, conjunto)"
    )
    trechos, circuits = tmp_path / "t.parquet", tmp_path / "c.parquet"
    con.execute(f"COPY t TO {quote_literal(trechos.as_posix())} (FORMAT parquet)")
    con.execute(f"COPY c TO {quote_literal(circuits.as_posix())} (FORMAT parquet)")
    audit = tmp_path / "audit.parquet"

    def statuses(per_rule_rules: tuple[JoinRule, ...]) -> dict[str, tuple[object, ...]]:
        build_join_audit(duckdb.connect(), trechos, circuits, audit, 2025, per_rule_rules)
        return {
            r[0]: r[1:]
            for r in duckdb.connect()
            .execute(f"SELECT trecho_id, status, regra, ctmt_cod_id FROM {parquet_relation(audit)}")
            .fetchall()
        }

    assert statuses(RULES)["2025:1#001"][0] == "sem_match"
    rows = statuses((*RULES, NAME_RULE))
    assert rows["2025:1#001"] == ("match", "R3_nome", "408000")
    # '408001' casa pela regra exata; o NOME '408000' do outro circuito não entra na disputa.
    assert rows["2026:2"] == ("match", "R1_exata", "408001")


def test_spaceless_rule_matches_double_spaced_codes(tmp_path: Path) -> None:
    # Enel SP: interrupções 'MAZ  0106' (dois espaços); BDGD COD_ID 'MAZ0106', NOME 'MAZ 0106'.
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t AS SELECT * FROM (VALUES "
        "('2025:1#001', '2025:1', 2025, 'nao_programada', 'MAZ  0106', '1', NULL, "
        "TIMESTAMP '2025-01-01 10:00', 5, 'Vento')) "
        "x(trecho_id, evento_id, ano, classe, alimentador, conjunto, municipio_ibge, inicio, "
        "afetados, causa_grupo)"
    )
    con.execute(
        "CREATE TABLE c AS SELECT * FROM (VALUES ('MAZ0106', 'MAZ 0106', 4, '1')) "
        "x(COD_ID, NOME, n_segmentos, conjunto)"
    )
    trechos, circuits = tmp_path / "t.parquet", tmp_path / "c.parquet"
    con.execute(f"COPY t TO {quote_literal(trechos.as_posix())} (FORMAT parquet)")
    con.execute(f"COPY c TO {quote_literal(circuits.as_posix())} (FORMAT parquet)")
    audit = tmp_path / "audit.parquet"
    build_join_audit(
        duckdb.connect(), trechos, circuits, audit, 2025, (*RULES, NAME_RULE, SPACELESS_RULE)
    )
    row = (
        duckdb.connect()
        .execute(f"SELECT status, regra, ctmt_cod_id FROM {parquet_relation(audit)}")
        .fetchone()
    )
    assert row == ("match", "R4_sem_espacos", "MAZ0106")


def _audit_rows(
    tmp_path: Path, feeders: list[str], circuits: list[tuple[str, str]]
) -> dict[str, tuple[object, ...]]:
    """Um trecho por código de `feeders`; circuitos (COD_ID, NOME) com geometria."""
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t (trecho_id VARCHAR, evento_id VARCHAR, ano INTEGER, classe VARCHAR, "
        "alimentador VARCHAR, conjunto VARCHAR, municipio_ibge VARCHAR, inicio TIMESTAMP, "
        "afetados INTEGER, causa_grupo VARCHAR)"
    )
    for i, feeder in enumerate(feeders):
        con.execute(
            "INSERT INTO t VALUES (?, ?, 2026, 'nao_programada', ?, '1', NULL, "
            "TIMESTAMP '2026-01-05 10:00', 5, 'Vento')",
            [f"2026:{i}", f"2026:{i}", feeder],
        )
    con.execute(
        "CREATE TABLE c (COD_ID VARCHAR, NOME VARCHAR, n_segmentos INTEGER, conjunto VARCHAR)"
    )
    for cod_id, name in circuits:
        con.execute("INSERT INTO c VALUES (?, ?, 4, '1')", [cod_id, name])
    trechos, circ = tmp_path / "t.parquet", tmp_path / "c.parquet"
    con.execute(f"COPY t TO {quote_literal(trechos.as_posix())} (FORMAT parquet)")
    con.execute(f"COPY c TO {quote_literal(circ.as_posix())} (FORMAT parquet)")
    audit = tmp_path / "audit.parquet"
    build_join_audit(duckdb.connect(), trechos, circ, audit, 2025, SP_RULES)
    return {
        r[0]: r[1:]
        for r in duckdb.connect()
        .execute(
            "SELECT alimentador, status, regra, ctmt_cod_id "
            f"FROM {parquet_relation(audit)} ORDER BY trecho_id"
        )
        .fetchall()
    }


def test_punctuation_rule_matches_slash_and_dash_codes(tmp_path: Path) -> None:
    # CPFL em 2026: 'jun/12' nas interrupções, 'JUN12' na BDGD; Elektro: 'IGU01-_AL023'.
    rows = _audit_rows(
        tmp_path,
        ["jun/12", "IGU01-_AL023", "mar/05"],
        [("JUN12", "JUN 12"), ("IGU01_AL023", "X"), ("771", "MAR-05")],
    )
    assert rows["jun/12"] == ("match", "R5_pontuacao", "JUN12")
    assert rows["IGU01-_AL023"] == ("match", "R5_pontuacao", "IGU01_AL023")
    # Pelo NOME do CTMT, como a R3, quando o COD_ID não confere.
    assert rows["mar/05"] == ("match", "R5_pontuacao", "771")


def test_punctuation_rule_keeps_two_candidates_ambiguous(tmp_path: Path) -> None:
    rows = _audit_rows(tmp_path, ["ab/1"], [("AB1", "P"), ("A-B1", "Q")])
    assert rows["ab/1"][:2] == ("ambiguo", "R5_pontuacao")


def test_punctuation_rule_ignores_codes_without_letters_or_digits(tmp_path: Path) -> None:
    rows = _audit_rows(tmp_path, ["/-/"], [("--", "__")])
    assert rows["/-/"][0] == "sem_match"


def test_punctuation_rule_runs_after_the_others_and_only_in_sp() -> None:
    assert PUNCTUATION_RULE not in RULES
    assert SP_RULES[-1] is PUNCTUATION_RULE
    assert SP_RULES[: len(RULES)] == RULES
