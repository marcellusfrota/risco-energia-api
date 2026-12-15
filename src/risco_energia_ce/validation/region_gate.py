"""Recomendação do gate SP-0 por distribuidora e para o estado (desenho §5, critérios).

Limiares e fórmulas do Ceará (`geo/granularity.classify`), nos mesmos anos (2025–2026):
- circuito: 99% ou mais dos trechos com um único circuito e 99% ou mais com geometria;
  abaixo disso, o circuito não sustenta o produto (NO-GO);
- município (2026): 99% ou mais dos trechos com código IBGE válido e 95% ou mais de acerto
  do município dominante; abaixo disso, a ficha por município fica condicional.

A recomendação vai ao usuário, que decide o gate.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from risco_energia_ce.geo.granularity import MAPPING_ACCURACY_MIN, REPRESENTABLE_MIN

GATE_YEARS = ("2025", "2026")
# Proposta (não vem do SPECS): o rótulo informa pouco se mais da metade dos circuitos é
# positiva em 90% ou mais das semanas. Vira CONDITIONAL, para o usuário decidir (SPECS §10).
ALMOST_ALWAYS_SHARE = 0.5
GO, CONDITIONAL, NO_GO = "GO", "CONDITIONAL", "NO-GO"


@dataclass(frozen=True)
class DistributorGate:
    slug: str
    localizable: float
    with_geometry: float
    municipality_code_valid: float
    municipality_accuracy: float
    weekly_label_almost_always: float
    recommendation: str
    reasons: tuple[str, ...]


def localizable_shares(
    join_metrics: Mapping[str, Any], years: Sequence[str] = GATE_YEARS
) -> tuple[float, float]:
    """(com circuito único, com geometria) sobre os trechos elegíveis dos anos."""
    regs = [join_metrics[y]["registros"] for y in years]
    eligible = sum(int(r["elegiveis"]) for r in regs)
    ok = sum(int(r["match_inequivoco"]) for r in regs)
    no_geometry = sum(int(r["geometria_ausente"]) for r in regs)
    return ok / eligible, 1 - no_geometry / eligible


def _pct(x: float) -> str:
    return f"{100 * x:.2f}%".replace(".", ",")


def distributor_gate(
    slug: str,
    join_metrics: Mapping[str, Any],
    municipality: Mapping[str, Any],
    prevalence: Mapping[str, Any],
) -> DistributorGate:
    localizable, geometry = localizable_shares(join_metrics)
    code_valid = int(municipality["codigo_ibge_valido"]) / int(municipality["trechos"])
    accuracy = int(municipality["acerto"]) / int(municipality["acerto_den"])
    circuits = int(prevalence["circuitos"])
    almost = int(prevalence["janelas"]["semana"]["circuitos_quase_sempre"]) / circuits
    reasons = []
    if localizable < REPRESENTABLE_MIN:
        reasons.append(f"localizáveis {_pct(localizable)} < 99%")
    if geometry < REPRESENTABLE_MIN:
        reasons.append(f"com geometria {_pct(geometry)} < 99%")
    if code_valid < REPRESENTABLE_MIN:
        reasons.append(f"trechos de 2026 com código IBGE válido {_pct(code_valid)} < 99%")
    if accuracy < MAPPING_ACCURACY_MIN:
        reasons.append(f"acerto do município {_pct(accuracy)} < 95%")
    if almost > ALMOST_ALWAYS_SHARE:
        reasons.append(f"{_pct(almost)} dos circuitos positivos em ≥ 90% das semanas")
    if localizable < REPRESENTABLE_MIN or geometry < REPRESENTABLE_MIN:
        recommendation = NO_GO
    elif reasons:
        recommendation = CONDITIONAL
    else:
        recommendation = GO
    return DistributorGate(
        slug, localizable, geometry, code_valid, accuracy, almost, recommendation, tuple(reasons)
    )


def state_gate(gates: Sequence[DistributorGate], capital: str) -> tuple[str, tuple[str, ...]]:
    """Sem GO ou CONDITIONAL na distribuidora da capital, o estado não vai ao ar (desenho §5)."""
    by_slug = {g.slug: g for g in gates}
    if capital not in by_slug or by_slug[capital].recommendation == NO_GO:
        return NO_GO, (f"{capital} sem GO: a capital e a região metropolitana ficariam sem ficha.",)
    pending = tuple(f"{g.slug}: {g.recommendation}" for g in gates if g.recommendation != GO)
    return (GO, ()) if not pending else (CONDITIONAL, pending)
