"""Páginas das distribuidoras (esquema 3 da publicação) para os testes, com valores fixos."""

import copy
from typing import Any

SHARES = {
    "sem_expurgo": 0.6,
    "dia_critico": 0.1,
    "emergencia": 0.1,
    "origem_externa": 0.0,
    "outros": 0.2,
}


def page(lines: list[dict[str, Any]], without: list[dict[str, Any]]) -> dict[str, Any]:
    """Uma página válida com as cidades `lines` (com ficha) e `without` (sem ficha)."""
    horizon = {
        "modelo": "J1",
        "criterios": [{"criterio": "brier_skill", "valor": 0.2, "limite": 0.0, "dentro": True}],
    }
    return {
        "cabecalho": {
            "circuitos": 2,
            "consumidores": 3000,
            "cidades_com_ficha": len(lines),
            "cidades_sem_ficha": len(without),
            "cidades_divididas": sum(1 for line in lines if line["dividida"]),
        },
        "serie": {
            "anos": [
                {
                    "ano": 2025,
                    "horas": 11.1,
                    "interrupcoes": 5.6,
                    "meses_sem_dado": [],
                    "piores_dias_parcela": 0.2,
                    "expurgo": SHARES,
                },
                {
                    "ano": 2026,
                    "horas": None,
                    "interrupcoes": None,
                    "meses_sem_dado": ["2026-09-01"],
                    "piores_dias_parcela": None,
                    "expurgo": None,
                },
            ],
            "recente": {
                "ano": 2026,
                "rotulo": "janeiro a setembro",
                "meses_fora": [9],
                "atual": {"horas": 10.8, "interrupcoes": 5.3, "expurgo": SHARES},
                "anterior": {"ano": 2025, "horas": 11.1, "interrupcoes": 5.63, "expurgo": SHARES},
            },
        },
        "carater": {
            "periodo": "outubro de 2025 a setembro de 2026",
            "duracao": {"mediana_min": 49, "parcela_acima_4h": 0.125, "parcela_acima_24h": 0.0027},
            "piores_dias": {"parcela": 0.11, "dias": [{"data": "2026-01-27", "parcela": 0.02}]},
            "programadas": 0.06,
            "hora_inicio": [1 / 24] * 24,
        },
        "cidades": {"media_horas": 13.5, "linhas": lines, "sem_ficha": without},
        "dados": {
            "dados_ate": "2026-09-30",
            "retrato": "2026-11-12",
            "ultimo_mes_publicado": "2026-09",
            "atraso_dias": 43,
            "meses_sem_dado": ["2022-09-01"],
            "por_ano": [
                {
                    "ano": 2026,
                    "lidos": 100,
                    "quase_duplicados": 2,
                    "sem_circuito_unico": 3,
                    "mantidos": 95,
                    "causas_sem_grupo": None,
                    "codigos_repetidos": 0,
                }
            ],
            "acerto_municipio": {"ano": 2026, "acertos": 90, "total": 100},
        },
        "modelo": {"semana": horizon, "mes": copy.deepcopy(horizon)},
    }


def with_pages(payload: dict[str, Any]) -> dict[str, Any]:
    """Cópia de `payload` no esquema 3, com a página de cada distribuidora montada a partir das
    cidades do próprio arquivo."""
    doc = copy.deepcopy(payload)
    doc["versao_esquema"] = 3
    data = doc["dados"]
    for distributor in data["distribuidoras"]:
        slug = distributor["codigo"]
        lines = [
            {
                "codigo": m["codigo"],
                "horas": m["horas"],
                "razao": 1.0,
                "faixa": "perto",
                "dividida": len(m["distribuidoras"]) > 1,
            }
            for m in data["municipios"]
            if slug in m["distribuidoras"]
        ]
        without = [
            {"codigo": s["codigo"], "motivo": s["motivo"]}
            for s in data["sem_ficha"]
            if slug in s["distribuidoras"]
        ]
        distributor["pagina"] = page(lines, without)
    return doc
