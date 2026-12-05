"""Relatório da perspectiva da quadra: seções, decisão da validação e fonte do RONI."""

from collections.abc import Callable
from typing import Any

from risco_energia_ce.product.season_outlook import build_outlook
from risco_energia_ce.reporting.outlook_report import render_outlook_report


def test_report_shows_method_validation_and_scenarios(
    outlook_world: Callable[[bool], dict[str, Any]],
) -> None:
    w = outlook_world(True)
    r = build_outlook(
        w["hours"],
        w["coverage"],
        w["uc"],
        w["rain_monthly"],
        w["rain_quadra"],
        w["temp_monthly"],
        w["roni"],
        w["years"],
        target_year=2027,
        draws=50,
    )
    r["fonte_roni"] = {"arquivo": "roni.html", "sha256": "ab" * 32}
    md = render_outlook_report(r)
    assert md.startswith("# Perspectiva da quadra chuvosa de 2027")
    assert "Cenários, não previsão" in md
    assert "| 2019 |" in md and "| Soma |" in md
    assert "o ajuste pelo clima **entra na tela**" in md
    assert "El Niño típico: 7,7 h" in md
    assert "Fonte do RONI: `roni.html`" in md
