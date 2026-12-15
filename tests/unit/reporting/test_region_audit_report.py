"""O relatório SP-0 traz a recomendação, os critérios e a tabela por distribuidora."""

from risco_energia_ce.reporting.region_audit_report import render_region_audit


def test_render_has_recommendation_and_rows() -> None:
    payload = {
        "estado": "São Paulo",
        "gerado_em": "2026-12-16T00:00:00Z",
        "recomendacao": {"estado": "CONDITIONAL", "motivos": ["elektro: CONDITIONAL"]},
        "distribuidoras": [
            {
                "slug": "enel_sp",
                "localizable": 0.995,
                "with_geometry": 0.999,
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
        "cobertura": {"todas": {"municipios": 645, "por_classe": {"ficha_propria": 600}}},
        "disco": {"data_raw_bytes": 1},
    }
    text = render_region_audit(payload)
    assert "Recomendação para o estado: **CONDITIONAL**" in text
    assert "| enel_sp | 99,5% |" in text
    assert "## 2. Critérios" in text
