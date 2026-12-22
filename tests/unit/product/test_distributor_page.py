import copy
from datetime import date, datetime
from typing import Any

import duckdb
import pandas as pd
import pytest

from risco_energia_ce.product.distributor_page import PageInputs, distributor_page, with_pages

DATA: dict[str, Any] = {
    "previsao": {"dados_ate": "2026-10-31"},
    "ficha": {
        "inicio": "2025-11-01",
        "fim_exclusivo": "2026-11-01",
        "meses_fora": [],
        "rotulo": "novembro de 2025 a outubro de 2026",
    },
    "municipios": [
        {"codigo": "A", "distribuidoras": ["x"]},
        {"codigo": "B", "distribuidoras": ["y"]},
    ],
    "sem_ficha": [{"codigo": "D", "motivo": "sem_registros", "distribuidoras": ["x"]}],
    "distribuidoras": [
        {"codigo": "x", "nome": "X", "notas": {"semana": [], "mes": []}},
        {"codigo": "y", "nome": "Y", "notas": {"semana": [], "mes": []}},
    ],
}
QUALITY: dict[str, Any] = {
    "por_ano": [
        {
            "ano": 2025,
            "lidos": 2,
            "quase_duplicados": 0,
            "sem_circuito_unico": 0,
            "mantidos": 2,
            "causas_sem_grupo": 0,
            "codigos_repetidos": 0,
        }
    ],
    "acerto_municipio": None,
    "publicacao": {"retrato": "2026-12-14", "ultimo_mes_publicado": "2026-10", "atraso_dias": 44},
}


def _inputs(con: duckdb.DuckDBPyConnection) -> PageInputs:
    con.execute(
        "CREATE TABLE h (hora TIMESTAMP, classe VARCHAR, expurgo VARCHAR, "
        "afetados BIGINT, uc_horas DOUBLE, trechos BIGINT)"
    )
    con.executemany(
        "INSERT INTO h VALUES (?, ?, ?, ?, ?, ?)",
        [
            (datetime(2025, 3, 1, 8), "nao_programada", "sem_expurgo", 10, 200.0, 1),
            (datetime(2026, 2, 1, 9), "nao_programada", "dia_critico", 20, 100.0, 1),
        ],
    )
    con.execute("CREATE TABLE d (mes DATE, duracao_teto_min INTEGER, afetados BIGINT)")
    con.execute("INSERT INTO d VALUES (DATE '2026-02-01', 300, 20)")
    return PageInputs(
        slug="x",
        hours="h",
        durations="d",
        network=pd.DataFrame({"CTMT": ["c1", "c2"], "uc_total": [60, 40]}),
        quality=QUALITY,
        missing=(date(2024, 6, 1),),
        model={"semana": {"modelo": "J1", "criterios": []}},
    )


CIRCUITS = pd.DataFrame(
    {
        "distribuidora": ["x", "y"],
        "municipio_ibge": ["A", "B"],
        "uc_total": [100, 80],
        "uc_horas": [150.0, 80.0],
    }
)


def test_character_period_says_the_months_left_out() -> None:
    """A conta do caráter tira os meses fora da ficha; o rótulo precisa dizer isso (SP, 2026)."""
    data = copy.deepcopy(DATA)
    data["ficha"]["meses_fora"] = ["2026-09-01"]
    data["ficha"]["meses_fora_rotulo"] = "setembro de 2026"
    con = duckdb.connect()
    p = distributor_page(con, _inputs(con), data, CIRCUITS, 50)
    assert p["carater"]["periodo"] == "novembro de 2025 a outubro de 2026, sem setembro de 2026"


def test_page_has_every_block() -> None:
    con = duckdb.connect()
    p = distributor_page(con, _inputs(con), DATA, CIRCUITS, 50)
    assert set(p) == {"cabecalho", "serie", "carater", "cidades", "dados", "modelo"}
    assert p["carater"]["periodo"] == DATA["ficha"]["rotulo"]
    assert p["carater"]["duracao"] == {
        "mediana_min": 300,
        "parcela_acima_4h": 1.0,
        "parcela_acima_24h": 0.0,
    }
    assert p["cabecalho"]["consumidores"] == 100 and p["cabecalho"]["circuitos"] == 2
    assert [a["ano"] for a in p["serie"]["anos"]] == list(range(2018, 2026))
    assert p["serie"]["anos"][-1]["horas"] == 2.0  # 200 horas-consumidor / 100 consumidores
    assert p["serie"]["anos"][6]["meses_sem_dado"] == ["2024-06-01"]
    assert p["serie"]["recente"]["atual"]["horas"] == 1.0
    assert p["cidades"]["linhas"] == [
        {"codigo": "A", "horas": 1.5, "razao": 1.0, "faixa": "perto", "dividida": False}
    ]
    assert p["dados"] == {
        "dados_ate": "2026-10-31",
        "retrato": "2026-12-14",
        "ultimo_mes_publicado": "2026-10",
        "atraso_dias": 44,
        "meses_sem_dado": ["2024-06-01"],
        "por_ano": QUALITY["por_ano"],
        "acerto_municipio": None,
    }
    assert p["modelo"] == {"semana": {"modelo": "J1", "criterios": []}}


def test_with_pages_copies() -> None:
    data = copy.deepcopy(DATA)
    out = with_pages(data, {"x": {"cabecalho": {}}, "y": {"cabecalho": {"circuitos": 1}}})
    assert out["distribuidoras"][0]["pagina"] == {"cabecalho": {}}
    assert out["distribuidoras"][1]["pagina"] == {"cabecalho": {"circuitos": 1}}
    assert "pagina" not in data["distribuidoras"][0]
    assert data == DATA


def test_with_pages_needs_a_page_for_every_distributor() -> None:
    with pytest.raises(KeyError, match="y"):
        with_pages(DATA, {"x": {}})
