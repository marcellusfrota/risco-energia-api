"""Arquivos que a rotina precisa para rodar em outra máquina (rotina na nuvem, D-066).

O pipeline diz quais são; quem transporta é o `luzometro-admin`. Os arquivos nacionais da
ANEEL ficam de fora: o ano que mudou é baixado dela, e os outros já têm extrato.
"""

from collections.abc import Collection, Mapping, Sequence
from pathlib import Path

from risco_energia_ce.config import (
    CIRCUITS_PATH,
    JOIN_AUDIT_PATH,
    PRODUCT_FITS_DIR,
    PRODUCT_RUNS,
    PRODUCT_SP_DIR,
    PRODUCT_STATE,
    PROJECT_ROOT,
    PUBLICATION_DIR,
)
from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.product.region_product import RegionProductPaths
from risco_energia_ce.product.state_build import ce_site_inputs, raw_by_year
from risco_energia_ce.product.update import YearState
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import SP

STATE, PUBLISH, REBUILD = "estado", "publicacao", "remontagem"
GROUPS = (STATE, PUBLISH, REBUILD)
PUBLISHED_STATES = ("ce", "sp")


def _files_under(directory: Path) -> list[Path]:
    return [p for p in directory.rglob("*") if p.is_file()]


def _ce_publish() -> list[Path]:
    # Sem `inputs.vitrine`: os produtos do site moram no banco da API (D-039).
    inputs = ce_site_inputs(product=True)
    return [
        inputs.panel,
        inputs.trechos,
        inputs.trechos_history,
        inputs.circuits_geo,
        inputs.municipalities,
        inputs.holdout,
        inputs.outlook,
        JOIN_AUDIT_PATH,
    ]


def _sp_publish() -> list[Path]:
    product, research = RegionProductPaths(PRODUCT_SP_DIR), RegionPaths(SP)
    # Os trechos do modelo são só um passo da remontagem, que os escreve de novo.
    rebuilt = {product.model_trechos(product.current, d.slug) for d in SP.distributors}
    return [
        *(p for p in _files_under(product.current) if p not in rebuilt),
        research.report("f1_holdout"),
        research.report("localizaveis_municipio"),
        research.circuits_municipality,
        research.municipalities,
    ]


def _rebuild(state: Mapping[int, YearState]) -> list[Path]:
    product, research = RegionProductPaths(PRODUCT_SP_DIR), RegionPaths(SP)
    files = [CIRCUITS_PATH, *(PROJECT_ROOT / s.extract_path for s in state.values())]
    for d in SP.distributors:
        paths = research.distributor(d.slug)
        files += [paths.trechos, paths.circuits, paths.shapes, paths.consumers]
        files += [product.extract(d.slug, raw) for raw in raw_by_year(state).values()]
    return files


def product_bundle(state: Mapping[int, YearState]) -> dict[str, list[Path]]:
    """Os arquivos de cada grupo: o estado (sempre), os da publicação (semana ou mês novo) e
    os da remontagem (arquivo novo da ANEEL)."""
    published = [PUBLICATION_DIR / f"{uf}.json" for uf in PUBLISHED_STATES]
    return {
        STATE: [PRODUCT_STATE, PRODUCT_RUNS, *published],
        PUBLISH: [*_ce_publish(), *_sp_publish(), *_files_under(PRODUCT_FITS_DIR)],
        REBUILD: _rebuild(state),
    }


def bundle_files(
    root: Path, groups: Mapping[str, Sequence[Path]], wanted: Collection[str] = GROUPS
) -> dict[str, tuple[str, ...]]:
    """Caminhos relativos a `root`, com `/`; cada arquivo só no primeiro grupo que o pede.

    Só os grupos `wanted` saem e precisam existir em disco: numa semana nova, a máquina da
    nuvem não tem os da remontagem.

    Raises:
        MissingInputError: falta algum arquivo dos grupos pedidos.
        ValueError: um arquivo está fora de `root`.
    """
    seen: set[str] = set()
    absent: list[str] = []
    out: dict[str, tuple[str, ...]] = {}
    for group, paths in groups.items():
        names = {p.relative_to(root).as_posix() for p in paths} - seen
        seen |= names
        if group not in wanted:
            continue
        absent += [n for n in sorted(names) if not (root / n).is_file()]
        out[group] = tuple(sorted(names))
    if absent:
        raise MissingInputError(f"Arquivos da rotina ausentes: {', '.join(absent)}")
    return out
