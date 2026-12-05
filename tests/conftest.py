import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from risco_energia_ce.validation.enso_mechanisms import MECHANISMS

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(relative: str) -> Any:
    return json.loads((FIXTURES / relative).read_text(encoding="utf-8"))


def _outlook_world(climate_signal: bool) -> dict[str, Any]:
    """Mundo sintético da perspectiva da quadra (dados de teste, nunca evidência).

    Quatro quadras de referência com chuva de 60, 140, 80 e 120 mm (média 100). Com sinal, as
    horas de raios por consumidor são 0,5·(1 + 0,8·x) por mês, com x = chuva ÷ 100 − 1; os
    outros mecanismos são constantes. Sem sinal, tudo é constante. Três quadras de El Niño na
    série longa (2001–2003: 50, 80 e 110 mm).
    """
    years = [2019, 2020, 2021, 2022]
    quadra_mm = {2019: 60.0, 2020: 140.0, 2021: 80.0, 2022: 120.0}
    temp = {2019: 30.0, 2020: 31.0, 2021: 29.0, 2022: 30.5}
    uc = pd.Series({"001": 10.0, "002": 30.0})
    per_uc = {"raios": 0.5, "vento e árvores": 0.2, "equipamento e sobrecarga": 0.3, "outras": 1.0}
    rows = []
    for ano in years:
        x = quadra_mm[ano] / 100 - 1
        for mes in (2, 3, 4, 5):
            for code, n in uc.items():
                for mech in MECHANISMS:
                    h = per_uc.get(mech, 0.0)
                    if mech == "raios" and climate_signal:
                        h *= 1 + 0.8 * x
                    rows.append(
                        {
                            "ano": ano,
                            "mes": mes,
                            "municipio_ibge": code,
                            "mecanismo": mech,
                            "uc_horas": h * n,
                        }
                    )
    long_mm = {2001: 50.0, 2002: 80.0, 2003: 110.0, **quadra_mm}
    roni = [
        {
            "ano": a,
            "mes": m,
            "estacao": "X",
            "roni": 1.0 if a < 2010 else (0.8 if (a == 2019 and m <= 3) else 0.0),
        }
        for a in sorted(long_mm)
        for m in range(1, 13)
    ]
    return {
        "hours": pd.DataFrame(rows),
        "coverage": [{"ano": a, "uc_horas": 1.0, "frac_usada": 1.0} for a in years],
        "uc": uc,
        "rain_monthly": pd.DataFrame(
            [
                {"ano": a, "mes": m, "chuva_mm": mm / 4}
                for a, mm in long_mm.items()
                for m in (2, 3, 4, 5)
            ]
        ),
        "rain_quadra": pd.DataFrame({"ano": list(long_mm), "chuva_mm": list(long_mm.values())}),
        "temp_monthly": pd.DataFrame(
            [{"ano": a, "mes": m, "temp_max": t} for a, t in temp.items() for m in range(1, 13)]
        ),
        "roni": pd.DataFrame(roni),
        "years": years,
    }


@pytest.fixture
def outlook_world() -> Callable[[bool], dict[str, Any]]:
    return _outlook_world
