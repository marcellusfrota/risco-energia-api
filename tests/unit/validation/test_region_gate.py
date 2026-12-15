"""Gate SP-0 (D-049): municípios que passam, acerto, rótulo e a capital (dados sintéticos)."""

from typing import Any

from risco_energia_ce.validation.region_gate import (
    CONDITIONAL,
    GO,
    NO_GO,
    distributor_gate,
    state_gate,
)


def _join(ok: int, nogeo: int, total: int = 1000) -> dict[str, Any]:
    reg = {"elegiveis": total, "match_inequivoco": ok, "geometria_ausente": nogeo}
    return {"2025": {"registros": reg}, "2026": {"registros": reg}}


def _prev(almost: int, circuits: int = 100) -> dict[str, Any]:
    return {"circuitos": circuits, "janelas": {"semana": {"circuitos_quase_sempre": almost}}}


MUN_OK = {"acerto": 980, "acerto_den": 1000, "codigo_ibge_valido": 995, "trechos": 1000}
MUN_LOW = {**MUN_OK, "acerto": 900}
MUN_FEW_CODES = {**MUN_OK, "codigo_ibge_valido": 950}
SOME = {"municipios": 24, "passam": 20}
NONE = {"municipios": 10, "passam": 0}


def test_distributor_gate_levels() -> None:
    go = distributor_gate("a", _join(995, 2), MUN_OK, _prev(10), SOME)
    assert go.recommendation == GO
    assert (go.municipalities, go.municipalities_passing) == (24, 20)
    nogo = distributor_gate("a", _join(995, 2), MUN_OK, _prev(10), NONE)
    assert nogo.recommendation == NO_GO
    assert any("nenhum município" in r for r in nogo.reasons)
    low = distributor_gate("a", _join(995, 2), MUN_LOW, _prev(10), SOME)
    assert low.recommendation == CONDITIONAL
    few = distributor_gate("a", _join(995, 2), MUN_FEW_CODES, _prev(10), SOME)
    assert few.recommendation == CONDITIONAL
    assert any("código IBGE" in r for r in few.reasons)
    assert distributor_gate("a", _join(995, 2), MUN_OK, _prev(60), SOME).recommendation == (
        CONDITIONAL
    )


def test_whole_distributor_localizable_is_only_information() -> None:
    gate = distributor_gate("a", _join(900, 50), MUN_OK, _prev(10), SOME)
    assert gate.recommendation == GO
    assert gate.localizable == 0.9
    assert gate.with_geometry == 0.95


def test_state_gate_depends_on_capital_municipality() -> None:
    go = distributor_gate("enel_sp", _join(995, 2), MUN_OK, _prev(10), SOME)
    cond = distributor_gate("elektro", _join(995, 2), MUN_LOW, _prev(10), SOME)
    assert state_gate([go], capital_passes=True) == (GO, ())
    assert state_gate([go, cond], capital_passes=True) == (CONDITIONAL, ("elektro: CONDITIONAL",))
    assert state_gate([go, cond], capital_passes=False)[0] == NO_GO
