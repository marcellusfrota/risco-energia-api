"""Arquivo de publicação → páginas das distribuidoras do estado (D-056).

No esquema 2 não há páginas (`None`). No esquema 3 toda distribuidora tem a dela, e as cidades da
página precisam bater com o resto do arquivo, pelas mesmas regras do pipeline
(`publication_checks`): uma cidade com ficha está nas fichas da distribuidora; uma sem ficha está
entre as cidades sem ficha do estado. Um arquivo incoerente levanta `ValueError` e não substitui o
anterior. Os nomes das cidades vêm do próprio arquivo.
"""

from collections.abc import Mapping

from luzometro_api.domain.distributor_data import (
    Criterion,
    DataQuality,
    HorizonModel,
    ModelCheck,
    MunicipalityAccuracy,
    YearQuality,
)
from luzometro_api.domain.distributor_page import (
    CityBand,
    DistributorCities,
    DistributorCity,
    DistributorCityWithoutSheet,
    DistributorHeader,
    DistributorPage,
    by_name,
)
from luzometro_api.infrastructure.publication.mapper_distributor_series import character, series
from luzometro_api.infrastructure.publication.mapper_state import REASONS
from luzometro_api.infrastructure.publication.schema import PublicationFile
from luzometro_api.infrastructure.publication.schema_distributor import (
    CitiesFile,
    DataQualityFile,
    DistributorPageFile,
    HorizonModelFile,
)
from luzometro_api.infrastructure.publication.schema_regions import MunicipalityFile
from luzometro_api.infrastructure.publication.schema_state import WithoutSheetFile

BANDS: Mapping[str, CityBand] = {"abaixo": "below", "perto": "near", "acima": "above"}


def _cities(
    slug: str,
    f: CitiesFile,
    sheets: Mapping[str, MunicipalityFile],
    without: Mapping[str, WithoutSheetFile],
) -> DistributorCities:
    with_sheet = []
    for line in f.linhas:
        found = sheets.get(line.codigo)
        if found is None or slug not in found.distribuidoras:
            raise ValueError(f"cidade {line.codigo} na página de {slug} fora das fichas dela")
        shown = not line.oculto  # a oculta nunca mostra números, mesmo que o arquivo traga
        band = BANDS[line.faixa] if shown and line.faixa is not None else None
        hours, ratio = (line.horas, line.razao) if shown else (None, None)
        with_sheet.append(
            DistributorCity(line.codigo, found.nome, line.dividida, line.oculto, hours, ratio, band)
        )
    without_sheet = []
    for item in f.sem_ficha:
        listed = without.get(item.codigo)
        if listed is None:
            raise ValueError(f"cidade {item.codigo} na página de {slug} fora das cidades sem ficha")
        without_sheet.append(
            DistributorCityWithoutSheet(item.codigo, listed.nome, REASONS[item.motivo])
        )
    return DistributorCities(f.media_horas, by_name(with_sheet), by_name(without_sheet))


def _data_quality(f: DataQualityFile) -> DataQuality:
    years = tuple(
        YearQuality(
            y.ano,
            y.lidos,
            y.quase_duplicados,
            y.sem_circuito_unico,
            y.mantidos,
            y.causas_sem_grupo,
            y.codigos_repetidos,
        )
        for y in f.por_ano
    )
    hit = f.acerto_municipio
    accuracy = MunicipalityAccuracy(hit.ano, hit.acertos, hit.total) if hit is not None else None
    return DataQuality(
        f.dados_ate,
        f.retrato,
        f.ultimo_mes_publicado,
        f.atraso_dias,
        tuple(f.meses_sem_dado),
        years,
        accuracy,
    )


def _horizon(f: HorizonModelFile) -> HorizonModel:
    criteria = tuple(Criterion(c.criterio, c.valor, c.limite, c.dentro) for c in f.criterios)
    return HorizonModel(f.modelo, criteria)


def _page(
    code: str,
    name: str,
    f: DistributorPageFile,
    sheets: Mapping[str, MunicipalityFile],
    without: Mapping[str, WithoutSheetFile],
) -> DistributorPage:
    h = f.cabecalho
    header = DistributorHeader(
        h.circuitos, h.consumidores, h.cidades_com_ficha, h.cidades_sem_ficha, h.cidades_divididas
    )
    return DistributorPage(
        code=code,
        name=name,
        header=header,
        series=series(f.serie),
        character=character(f.carater),
        cities=_cities(code, f.cidades, sheets, without),
        data_quality=_data_quality(f.dados),
        model=ModelCheck(_horizon(f.modelo.semana), _horizon(f.modelo.mes)),
    )


def distributor_pages(file: PublicationFile) -> tuple[DistributorPage, ...] | None:
    """Uma página por distribuidora, na ordem do catálogo; `None` no esquema 2."""
    if file.versao_esquema == 2:
        return None
    data = file.dados
    sheets = {m.codigo: m for m in data.municipios}
    without = {s.codigo: s for s in data.sem_ficha}
    pages = []
    for d in data.distribuidoras:
        if d.pagina is None:
            raise ValueError(f"esquema 3 sem a página da distribuidora {d.codigo}")
        pages.append(_page(d.codigo, d.nome, d.pagina, sheets, without))
    return tuple(pages)
