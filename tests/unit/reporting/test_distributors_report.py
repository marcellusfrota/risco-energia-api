"""Relatório de conferência da página da distribuidora (markdown)."""

import copy
from typing import Any

from risco_energia_ce.product.distributors_report import EXPURGO_DICTIONARY
from risco_energia_ce.reporting.distributors_report import render_distributors_report

SHARES = {
    "sem_expurgo": 0.6,
    "dia_critico": 0.1,
    "emergencia": 0.2,
    "origem_externa": 0.0,
    "outros": 0.1,
}

FULL_PAGE: dict[str, Any] = {
    "cabecalho": {
        "circuitos": 740,
        "consumidores": 4153928,
        "cidades_com_ficha": 168,
        "cidades_sem_ficha": 16,
        "cidades_divididas": 0,
    },
    "serie": {
        "anos": [
            {
                "ano": 2022,
                "horas": 10.2,
                "interrupcoes": 5.18,
                "meses_sem_dado": ["2022-09-01"],
                "piores_dias_parcela": 0.3852,
                "expurgo": SHARES,
            }
        ],
        "recente": {
            "ano": 2026,
            "rotulo": "janeiro a setembro",
            "meses_fora": [],
            "atual": {"horas": 10.8, "interrupcoes": 5.3, "expurgo": SHARES},
            "anterior": {"ano": 2025, "horas": 11.1, "interrupcoes": 5.63, "expurgo": SHARES},
        },
    },
    "carater": {
        "periodo": "outubro de 2025 a setembro de 2026",
        "duracao": {"mediana_min": 49, "parcela_acima_4h": 0.125, "parcela_acima_24h": 0.0027},
        "piores_dias": {"parcela": 0.1147, "dias": [{"data": "2026-01-27", "parcela": 0.0183}]},
        "programadas": 0.0641,
        "hora_inicio": [1 / 24] * 24,
    },
    "cidades": {
        "media_horas": 13.5,
        "linhas": [
            {
                "codigo": "2300101",
                "horas": 16.9,
                "razao": 1.25,
                "faixa": "perto",
                "dividida": False,
            },
            {"codigo": "2300150", "oculto": True, "dividida": True},
        ],
        "sem_ficha": [{"codigo": "2300804", "motivo": "atendida_por_vizinhos"}],
    },
    "dados": {
        "dados_ate": "2026-09-30",
        "retrato": "2026-11-12",
        "ultimo_mes_publicado": "2026-09",
        "atraso_dias": 43,
        "meses_sem_dado": ["2022-09-01"],
        "por_ano": [
            {
                "ano": 2022,
                "lidos": 342787,
                "quase_duplicados": 0,
                "sem_circuito_unico": 3139,
                "mantidos": 339648,
                "causas_sem_grupo": 5,
                "codigos_repetidos": 0,
            }
        ],
        "acerto_municipio": {"ano": 2026, "acertos": 319564, "total": 326207},
    },
    "modelo": {
        "semana": {
            "modelo": "J1",
            "criterios": [
                {"criterio": "brier_skill", "valor": 0.216, "limite": 0.0, "dentro": True},
                {"criterio": "ece", "valor": 0.031, "limite": 0.03, "dentro": False},
            ],
        }
    },
}


def _sparse_page() -> dict[str, Any]:
    """Página com tudo o que pode faltar: sem recente, sem caráter, sem acerto."""
    page = copy.deepcopy(FULL_PAGE)
    page["serie"]["anos"][0].update(
        horas=None, interrupcoes=None, piores_dias_parcela=None, expurgo=None
    )
    page["serie"]["recente"] = None
    page["carater"].update(duracao=None, piores_dias=None, programadas=None)
    page["dados"].update(acerto_municipio=None, retrato=None, atraso_dias=None)
    page["dados"]["por_ano"][0].update(causas_sem_grupo=None, codigos_repetidos=None)
    page["modelo"] = {}
    return page


def minimal_report() -> dict[str, Any]:
    return {
        "gerado_em": "2026-12-21T12:00:00+00:00",
        "publicacoes": {
            "ce": {"caminho": "novo/ce.json", "gerado_em": "x", "versao_esquema": 3, "bytes": 9},
            "sp": {"caminho": "novo/sp.json", "gerado_em": "x", "versao_esquema": 3, "bytes": 9},
        },
        "paginas": {
            "ce": [{"codigo": "enel_ce", "nome": "Enel CE", "pagina": FULL_PAGE}],
            "sp": [{"codigo": "x", "nome": "Distribuidora X", "pagina": _sparse_page()}],
        },
        "tamanhos": {
            "ce": {
                "paginas": {"enel_ce": 100},
                "soma_paginas": 100,
                "arquivo": 9,
                "referencia": {"versao_esquema": 2, "bytes": 5},
            },
            "sp": {"paginas": {"x": 50}, "soma_paginas": 50, "arquivo": 9, "referencia": None},
        },
        "expurgo": {
            "dicionario": EXPURGO_DICTIONARY,
            "valores": {
                "enel_ce": [
                    {"leiaute": "antigo", "valor": "0", "grupo": "sem_expurgo", "trechos": 2}
                ],
                "x": [],
            },
        },
        "ce_regras_mantidos": {
            "2025": {
                "juncao_auditada": {
                    "lidos": 3,
                    "quase_duplicados": 0,
                    "sem_circuito_unico": 1,
                    "mantidos": 2,
                },
                "circuitos_com_rede": {
                    "lidos": 3,
                    "quase_duplicados": 0,
                    "sem_circuito_unico": 0,
                    "mantidos": 3,
                },
            }
        },
        "retratos": {
            "ce": {
                "ano": 2026,
                "estado": {"tamanho_bytes": 10, "retrato": "2026-11-12"},
                "disco_bytes": 12,
                "batem": False,
                "retrato_usado": "2026-11-12",
            },
            "sp": {
                "ano": 2026,
                "estado": {"tamanho_bytes": 10, "retrato": "2026-11-12"},
                "manifesto": [{"tamanho_bytes": 12, "retrato": "2026-12-14"}],
                "disco_bytes": 12,
                "escolhido": "2026-12-14",
            },
            "achado": "O estado está defasado.",
        },
    }


def test_report_has_one_section_per_distributor() -> None:
    md = render_distributors_report(minimal_report())
    assert md.count("\n## ") >= 2 and "Enel CE" in md and "Distribuidora X" in md


def test_report_shows_the_numbers_and_their_status() -> None:
    md = render_distributors_report(minimal_report())
    # Contagens com ponto de milhar, acerto como fração, critério fora do limite, código 6.
    assert "342.787" in md and "319.564 / 326.207" in md
    assert "ece" in md and "fora" in md
    assert "Ocorridas em dia crítico" in md
    assert "CONFIRMADO_EM_DADOS" in md and "DOCUMENTADO" in md
    assert "2022-09" in md and "O estado está defasado." in md
