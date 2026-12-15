"""Gate SP-0: limiares do Ceará por distribuidora e regra do estado (dados sintéticos)."""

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


def test_distributor_gate_levels() -> None:
    assert distributor_gate("a", _join(995, 2), MUN_OK, _prev(10)).recommendation == GO
    low_match = distributor_gate("a", _join(980, 2), MUN_OK, _prev(10))
    assert low_match.recommendation == NO_GO
    assert any("localizáveis" in r for r in low_match.reasons)
    assert distributor_gate("a", _join(995, 30), MUN_OK, _prev(10)).recommendation == NO_GO
    assert distributor_gate("a", _join(995, 2), MUN_LOW, _prev(10)).recommendation == CONDITIONAL
    few = distributor_gate("a", _join(995, 2), MUN_FEW_CODES, _prev(10))
    assert few.recommendation == CONDITIONAL
    assert any("código IBGE" in r for r in few.reasons)
    assert distributor_gate("a", _join(995, 2), MUN_OK, _prev(60)).recommendation == CONDITIONAL


def test_state_gate_depends_on_capital() -> None:
    go = distributor_gate("enel_sp", _join(995, 2), MUN_OK, _prev(10))
    cond = distributor_gate("elektro", _join(995, 2), MUN_LOW, _prev(10))
    nogo = distributor_gate("enel_sp", _join(900, 2), MUN_OK, _prev(10))
    assert state_gate([go], "enel_sp") == (GO, ())
    assert state_gate([go, cond], "enel_sp")[0] == CONDITIONAL
    assert state_gate([nogo, cond], "enel_sp")[0] == NO_GO
    assert state_gate([cond], "enel_sp")[0] == NO_GO  # capital ausente
