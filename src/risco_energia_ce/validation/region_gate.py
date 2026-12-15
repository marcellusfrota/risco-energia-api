"""Recomendação do gate SP-0 por distribuidora e para o estado (SPECS §6.5, D-049).

Os limiares do Ceará (`geo/granularity`) não mudam. Os 99% de trechos localizáveis e com
geometria são medidos em cada município, em 2026, somando as distribuidoras
(`geo/municipality_localizable`). Um município abaixo disso fica sem ficha própria, e os
circuitos seguem o município dominante.
- distribuidora: NO-GO se nenhum município dela passar; CONDITIONAL se o acerto do município
  dominante ficar abaixo de 95%, se menos de 99% dos trechos de 2026 tiverem código IBGE
  válido ou se o rótulo estiver saturado; senão, GO. Os localizáveis da distribuidora inteira
  (2025–2026) ficam no relatório só como informação;
- estado: sem ficha própria para a capital, NO-GO.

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
    municipalities: int
    municipalities_passing: int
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
    municipal: Mapping[str, int],
) -> DistributorGate:
    """`municipal`: municípios da distribuidora em 2026 e quantos passam (`passam`)."""
    localizable, geometry = localizable_shares(join_metrics)
    code_valid = int(municipality["codigo_ibge_valido"]) / int(municipality["trechos"])
    accuracy = int(municipality["acerto"]) / int(municipality["acerto_den"])
    circuits = int(prevalence["circuitos"])
    almost = int(prevalence["janelas"]["semana"]["circuitos_quase_sempre"]) / circuits
    total, passing = int(municipal["municipios"]), int(municipal["passam"])
    reasons = []
    if passing == 0:
        reasons.append("nenhum município com 99% ou mais dos trechos localizáveis")
    if code_valid < REPRESENTABLE_MIN:
        reasons.append(f"trechos de 2026 com código IBGE válido {_pct(code_valid)} < 99%")
    if accuracy < MAPPING_ACCURACY_MIN:
        reasons.append(f"acerto do município {_pct(accuracy)} < 95%")
    if almost > ALMOST_ALWAYS_SHARE:
        reasons.append(f"{_pct(almost)} dos circuitos positivos em ≥ 90% das semanas")
    if passing == 0:
        recommendation = NO_GO
    elif reasons:
        recommendation = CONDITIONAL
    else:
        recommendation = GO
    return DistributorGate(
        slug,
        localizable,
        geometry,
        total,
        passing,
        code_valid,
        accuracy,
        almost,
        recommendation,
        tuple(reasons),
    )


def state_gate(
    gates: Sequence[DistributorGate], capital_passes: bool
) -> tuple[str, tuple[str, ...]]:
    """Sem ficha própria para a capital, o estado não vai ao ar (D-049)."""
    if not capital_passes:
        return NO_GO, ("A capital não tem 99% dos trechos localizáveis: sem ficha própria.",)
    pending = tuple(f"{g.slug}: {g.recommendation}" for g in gates if g.recommendation != GO)
    return (GO, ()) if not pending else (CONDITIONAL, pending)
