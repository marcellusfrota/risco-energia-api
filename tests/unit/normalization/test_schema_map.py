"""Fato gerador: separador ';' (a partir de 2023), '-' (de 2018 a meados de 2023) e '/'.

A barra aparece em distribuidoras de SP: a Elektro em todos os anos, a CPFL até 2023 e a
EDP SP até 2021. Nenhum arquivo do Ceará a usa.
"""

import duckdb

from risco_energia_ce.normalization.schema_map import schema_for


def parts(value: str, year: int = 2019) -> tuple[object, ...]:
    s = schema_for(year)
    sql = (
        f"SELECT {s.cause_origin_sql}, {s.cause_type_sql}, {s.cause_group_sql}, "
        f'{s.cause_detail_sql} FROM (SELECT ? AS "DscFatoGeradorInterrupcao")'
    )
    row = duckdb.connect().execute(sql, [value]).fetchone()
    assert row is not None
    return tuple(row)


EXPECTED = ("Interna", "Não programada", "Meio ambiente", "Descarga Atmosférica")


def test_semicolon_and_hyphen_separators_give_the_same_parts() -> None:
    assert parts("Interna;Não programada;Meio ambiente;Descarga Atmosférica") == EXPECTED
    assert parts("Interna-Não programada-Meio ambiente-Descarga Atmosférica") == EXPECTED
    assert parts("Interna;Não programada;Meio ambiente;Descarga Atmosférica", 2025) == EXPECTED


def test_hyphen_inside_the_detail_is_kept() -> None:
    assert parts("Interna-Não programada-Terceiros-Curto-circuito na rede")[3] == (
        "Curto-circuito na rede"
    )


def test_three_parts_without_detail() -> None:
    assert parts("Interna-Não programada-Não classificada") == (
        "Interna",
        "Não programada",
        "Não classificada",
        None,
    )


def test_slash_separator() -> None:
    assert parts("Interna/Não programada/Meio ambiente/Descarga Atmosférica") == EXPECTED
    assert parts("Interna/Não programada/Meio ambiente/Descarga Atmosférica", 2025) == EXPECTED
    assert parts("Interna/Nao Programada") == ("Interna", "Nao Programada", None, None)
    assert parts("Interna/Nao Programada/Terceiros/Poste/estrutura")[3] == "Poste/estrutura"


def test_2026_dates_accept_text_and_timestamp() -> None:
    # O retrato de 2026 publicado em 2026-12-14 trouxe as datas como TIMESTAMP; antes,
    # texto AAAA-MM-DD HH:MM:SS. As duas formas têm de dar o mesmo instante.
    s = schema_for(2026)
    con = duckdb.connect()
    for expr, column in ((s.start_sql, "DatInicioInterrupcao"), (s.end_sql, "DatFimInterrupcao")):
        as_text = con.execute(
            f"SELECT {expr} FROM (SELECT '2026-01-28 09:55:00' AS \"{column}\")"
        ).fetchone()
        as_timestamp = con.execute(
            f"SELECT {expr} FROM (SELECT TIMESTAMP '2026-01-28 09:55:00' AS \"{column}\")"
        ).fetchone()
        assert as_text == as_timestamp
        assert as_text is not None and str(as_text[0]) == "2026-01-28 09:55:00"
