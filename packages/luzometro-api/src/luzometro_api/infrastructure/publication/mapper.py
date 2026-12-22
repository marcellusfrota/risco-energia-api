"""Arquivo de publicação de um estado → instantâneo do domínio."""

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.domain.distributors import Distributor
from luzometro_api.domain.meta import (
    Calibration,
    CauseText,
    Coverage,
    FinalTest,
    ForecastCalendar,
    Meta,
    MonthProfile,
    SheetPeriod,
)
from luzometro_api.domain.season import Mechanism, SeasonOutlook, SeasonScenario
from luzometro_api.domain.state import StateOverview
from luzometro_api.domain.states import StateInfo
from luzometro_api.infrastructure.publication import mapper_regions as regions
from luzometro_api.infrastructure.publication.mapper_distributor import distributor_pages
from luzometro_api.infrastructure.publication.mapper_state import (
    check_codes,
    distributors,
    state_info,
    without_sheet,
)
from luzometro_api.infrastructure.publication.schema import (
    DataFile,
    ForecastFile,
    PublicationFile,
    SeasonMetaFile,
    SheetFile,
)


def _forecast(f: ForecastFile) -> ForecastCalendar:
    test = f.teste_final
    final_test = (
        FinalTest(
            label=test.rotulo,
            week=Calibration(test.semana.prevista, test.semana.observada),
            month=Calibration(test.mes.prevista, test.mes.observada),
        )
        if test is not None
        else None
    )
    return ForecastCalendar(
        today=f.hoje,
        today_label=f.hoje_rotulo,
        week_start=f.semana_inicio,
        week_label=f.semana_rotulo,
        month_start=f.mes_inicio,
        month_label=f.mes_rotulo,
        data_until=f.dados_ate,
        data_until_label=f.dados_ate_rotulo,
        fit_until_label=f.ajuste_ate_rotulo,
        final_test=final_test,
    )


def _season_outlook(q: SeasonMetaFile | None) -> SeasonOutlook | None:
    if q is None:
        return None
    scenarios = tuple(
        SeasonScenario(
            id=c.id,
            name=c.nome,
            rain=c.chuva,
            temperature=c.temperatura,
            extrapolation=c.extrapolacao,
            mechanisms=tuple(Mechanism(k, v) for k, v in c.mecanismos.items()),
        )
        for c in q.cenarios
    )
    return SeasonOutlook(
        year=q.ano,
        reference_years=q.referencia,
        use_climate=q.usar_clima,
        el_nino_seasons=q.quadras_el_nino,
        first_el_nino_year=q.primeiro_ano_el_nino,
        reference_rain_range=q.faixa_chuva_referencia,
        scenarios=scenarios,
    )


def _causes(d: DataFile) -> tuple[CauseText, ...]:
    if len(d.nomes_causas) != len(d.textos_causas):
        raise ValueError("nomes_causas e textos_causas têm tamanhos diferentes")
    return tuple(
        CauseText(key, t.nome, t.exemplos, t.origem)
        for key, t in zip(d.nomes_causas, d.textos_causas, strict=True)
    )


def _sheet(f: SheetFile) -> SheetPeriod:
    return SheetPeriod(
        start=f.inicio,
        end_exclusive=f.fim_exclusivo,
        label=f.rotulo,
        withheld_label=f.retido_rotulo,
        months=f.meses,
        excluded_months=tuple(f.meses_fora),
        excluded_label=f.meses_fora_rotulo,
    )


def _meta(
    d: DataFile, state: StateOverview, info: StateInfo, catalog: tuple[Distributor, ...]
) -> Meta:
    return Meta(
        generated_label=d.gerado_em_rotulo,
        forecast=_forecast(d.previsao),
        sheet=_sheet(d.ficha),
        month_profile=MonthProfile(d.perfil_meses.anos, d.perfil_meses.rotulo),
        causes=_causes(d),
        coverage=Coverage(
            municipalities=state.municipality_count,
            circuits=state.circuit_count,
            customers=state.customers,
            min_customers_per_circuit=d.uc_minimo_circuito,
        ),
        season=_season_outlook(d.quadra),
        state=info,
        distributors=catalog,
    )


def to_snapshot(file: PublicationFile, version: str) -> Snapshot:
    """Converte o arquivo validado. `ValueError` se ele for incoerente."""
    data = file.dados
    info = state_info(data.uf)
    catalog = distributors(data.distribuidoras)
    by_code = {d.code: d for d in catalog}
    check_codes(info, [m.codigo for m in data.municipios] + [s.codigo for s in data.sem_ficha])
    overview = regions.state(data.estado)
    return Snapshot(
        version=version,
        generated_at=file.gerado_em,
        meta=_meta(data, overview, info, catalog),
        state=overview,
        municipalities=tuple(regions.municipality(m, info.code, by_code) for m in data.municipios),
        without_sheet=tuple(without_sheet(s, by_code) for s in data.sem_ficha),
        distributor_pages=distributor_pages(file),
    )
