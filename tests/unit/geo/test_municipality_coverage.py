"""Município dominante, acerto, checagens da ficha e cobertura (dados sintéticos)."""

from pathlib import Path

import duckdb
import pandas as pd

from risco_energia_ce.geo.municipality_coverage import (
    circuit_table,
    dominant_municipalities,
    municipality_coverage,
    municipality_evidence,
    served_municipalities,
    sheet_checks,
)


def _trechos(path: Path) -> Path:
    # A: 3 trechos em 3550308 e 1 em 3509502; B: 2 em 3509502; C: 1 no Paraná; D: sem código.
    pd.DataFrame(
        {
            "ano": [2026] * 8 + [2025],
            "alimentador": ["A", "A", "A", "A", "B", "B", "C", "D", "A"],
            "municipio_ibge": [
                "3550308",
                "3550308",
                "3550308",
                "3509502",
                "3509502",
                "3509502",
                "4106902",
                None,
                None,
            ],
        }
    ).to_parquet(path)
    return path


def test_dominant_and_accuracy(tmp_path: Path) -> None:
    con, t = duckdb.connect(), _trechos(tmp_path / "t.parquet")
    dom = dominant_municipalities(con, t, 2026)
    assert dom.set_index("alimentador")["municipio_ibge"].to_dict() == {
        "A": "3550308",
        "B": "3509502",
        "C": "4106902",
    }
    ev = municipality_evidence(con, t, "35", 2026)
    assert (ev["trechos"], ev["codigo_ibge_valido"], ev["codigo_ibge_do_estado"]) == (8, 7, 6)
    # Método do Ceará: D (só código vazio) acerta 1 de 1. Sem nulos, D sai da conta.
    assert (ev["acerto"], ev["acerto_den"]) == (7, 8)
    assert (ev["acerto_sem_nulos"], ev["acerto_sem_nulos_den"]) == (6, 7)
    assert ev["alimentadores_fora_do_estado"] == 1


def test_sheet_checks_and_coverage(tmp_path: Path) -> None:
    con, t = duckdb.connect(), _trechos(tmp_path / "t.parquet")
    dom = dominant_municipalities(con, t, 2026)
    consumers = pd.DataFrame({"CTMT": ["A", "B", "C"], "uc_total": [1000, 30, 80]})
    shapes = pd.DataFrame({"CTMT": ["A", "B", "C", "E"]})
    circuits = circuit_table(dom, consumers, shapes, "x")

    checks = sheet_checks(circuits, "35", 50)
    assert checks["circuitos_com_rede"] == 4
    assert checks["sem_uc"] == 1  # E
    assert checks["abaixo_do_minimo"] == 1  # B, 30 UCs
    assert checks["fora_do_estado"] == 1  # C
    assert checks["sem_municipio"] == 1  # E

    served = served_municipalities(con, {"x": t}, 2026)
    municipalities = [("3509502", "Campinas"), ("3550308", "São Paulo"), ("3500105", "Adamantina")]
    cov = municipality_coverage(municipalities, circuits, served, 50)
    classes = {row["municipio_ibge"]: row["classe"] for row in cov["lista"]}
    assert classes == {
        "3550308": "ficha_propria",
        "3509502": "atendido_por_vizinhos",  # só 30 UCs no circuito dominante
        "3500105": "sem_dados",
    }
    assert cov["por_classe"] == {"ficha_propria": 1, "atendido_por_vizinhos": 1, "sem_dados": 1}


def test_dominant_by_bdgd_circuit_uses_the_join(tmp_path: Path) -> None:
    # Enel SP: o trecho diz 'MAZ  0106' e a BDGD 'MAZ0106'; a ficha precisa do código da BDGD.
    path = tmp_path / "juncao.parquet"
    pd.DataFrame(
        {
            "ano": [2026, 2026, 2026, 2026],
            "alimentador": ["MAZ  0106", "MAZ  0106", "MAZ  0106", "XYZ  0101"],
            "ctmt_cod_id": ["MAZ0106", "MAZ0106", "MAZ0106", None],
            "municipio_ibge": ["3550308", "3550308", "3509502", "3550308"],
        }
    ).to_parquet(path)
    dom = dominant_municipalities(duckdb.connect(), path, 2026, key="ctmt_cod_id")
    assert dom[["alimentador", "municipio_ibge", "n_dom", "n_tot"]].values.tolist() == [
        ["MAZ0106", "3550308", 2, 3]
    ]
