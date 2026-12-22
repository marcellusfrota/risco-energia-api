"""Página da distribuidora no arquivo → série e caráter do domínio (D-056)."""

from luzometro_api.domain.distributor_series import (
    DistributorCharacter,
    DistributorSeries,
    DurationProfile,
    ExclusionShares,
    PeriodValues,
    RecentComparison,
    WorstDay,
    WorstDays,
    YearPoint,
)
from luzometro_api.infrastructure.publication.schema_distributor_series import (
    CharacterFile,
    ExpurgoFile,
    PeriodFile,
    SeriesFile,
)


def _shares(f: ExpurgoFile | None) -> ExclusionShares | None:
    if f is None:
        return None
    return ExclusionShares(f.sem_expurgo, f.dia_critico, f.emergencia, f.origem_externa, f.outros)


def _period(f: PeriodFile) -> PeriodValues:
    return PeriodValues(f.horas, f.interrupcoes, _shares(f.expurgo))


def series(f: SeriesFile) -> DistributorSeries:
    years = tuple(
        YearPoint(
            y.ano,
            y.horas,
            y.interrupcoes,
            tuple(y.meses_sem_dado),
            y.piores_dias_parcela,
            _shares(y.expurgo),
        )
        for y in f.anos
    )
    r = f.recente
    recent = (
        RecentComparison(
            year=r.ano,
            label=r.rotulo,
            months_out=tuple(r.meses_fora),
            current=_period(r.atual),
            previous_year=r.anterior.ano,
            previous=_period(r.anterior),
        )
        if r is not None
        else None
    )
    return DistributorSeries(years, recent)


def character(f: CharacterFile) -> DistributorCharacter:
    d, w = f.duracao, f.piores_dias
    duration = (
        DurationProfile(d.mediana_min, d.parcela_acima_4h, d.parcela_acima_24h)
        if d is not None
        else None
    )
    worst = (
        WorstDays(w.parcela, tuple(WorstDay(x.data, x.parcela) for x in w.dias))
        if w is not None
        else None
    )
    hours = tuple(f.hora_inicio) if f.hora_inicio is not None else None
    return DistributorCharacter(f.periodo, duration, worst, f.programadas, hours)
