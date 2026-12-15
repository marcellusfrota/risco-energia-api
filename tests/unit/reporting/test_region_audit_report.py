"""O relatório SP-0 traz a recomendação, os critérios, as distribuidoras e os municípios."""

from risco_energia_ce.reporting.region_audit_report import render_region_audit


def test_render_has_recommendation_rows_and_municipalities() -> None:
    payload = {
        "estado": "São Paulo",
        "gerado_em": "2026-12-16T00:00:00Z",
        "recomendacao": {"estado": "CONDITIONAL", "motivos": ["elektro: CONDITIONAL"]},
        "distribuidoras": [
            {
                "slug": "enel_sp",
                "localizable": 0.995,
                "with_geometry": 0.999,
                "municipalities": 24,
                "municipalities_passing": 20,
                "municipality_code_valid": 0.998,
                "municipality_accuracy": 0.97,
                "weekly_label_almost_always": 0.1,
                "recommendation": "GO",
                "reasons": [],
            }
        ],
        "interrupcoes": {
            "enel_sp": {"trechos_total": 10, "ultimo_mes_com_volume": 9, "atraso_dias": 75}
        },
        "prevalencia": {"estado": {"janelas": {}}, "ceara": {"janelas": {}}},
        "cobertura": {
            "municipios": 645,
            "por_classe": {"ficha_propria": 600},
            "divididos_entre_distribuidoras": 3,
        },
        "localizaveis_municipio": {
            "ano": 2026,
            "limiar": 0.99,
            "ficha_propria": {
                "municipios": 600,
                "passam": 500,
                "uc_que_passam": 75,
                "uc_total": 100,
            },
            "capital": {"municipio_ibge": "3550308", "trechos": 1000, "parcela_localizavel": 0.995},
            "abaixo_do_limiar": [
                {
                    "municipio_ibge": "3518800",
                    "nome": "Guarulhos",
                    "uc_total": 50,
                    "trechos": 200,
                    "parcela_localizavel": 0.9231,
                }
            ],
            "abaixo_do_limiar_total": 100,
        },
        "disco": {"data_raw_bytes": 1},
    }
    text = render_region_audit(payload)
    assert "Recomendação para o estado: **CONDITIONAL**" in text
    assert "| enel_sp | 20 de 24 | 99,5% |" in text
    assert "## 2. Critérios" in text
    assert "500 de 600 municípios com ficha própria passam" in text
    assert "(75,0%)" in text
    assert "| Guarulhos | 3518800 | 50 | 200 | 92,31% |" in text
