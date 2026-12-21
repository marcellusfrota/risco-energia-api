"""Dados do produto de um estado com várias distribuidoras (D-054 §5.3).

Pasta própria (`data/produto/sp/`); os artefatos da pesquisa, evidência do gate, ficam
intocados. Para cada distribuidora, uma de cada vez (para limitar a memória):
1. extratos dos anos da rotina (2025 e 2026), tirados do arquivo nacional que a rotina já
   baixa para o CE;
2. trechos: os da pesquisa até 2024 mais os novos (cada ano é independente: `evento_id`
   começa pelo ano);
3. casamento com a BDGD da pesquisa, com as regras do estado (em SP, até a R5);
4. trechos do modelo (sem quase-duplicatas, circuito único; D-046) e rede dos circuitos;
5. painel circuito-dia até "dados até", a competência comum de todas as distribuidoras;
6. agregados e registro de qualidade da página da distribuidora (D-056), gravados antes de
   apagar os trechos completos.
Depois, os trechos e os circuitos de todas, com a chave `distribuidora|código`, para a
ficha. Tudo é montado em `novo/` e trocado de uma vez com `atual/`.
"""

import json
import logging
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.config import (
    BDGD_REFERENCE_YEAR,
    DISTRIBUTOR_SERIES_FIRST_YEAR,
    PANEL_WINDOW,
    PRODUCT_SP_MEMORY_LIMIT,
    PRODUCT_SP_THREADS,
)
from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.ingestion.interruptions import extract_distributor
from risco_energia_ce.matching.feeder_join import JoinRule, build_join_audit
from risco_energia_ce.modeling.panel import build_panel
from risco_energia_ce.modeling.region_inputs import write_model_inputs
from risco_energia_ce.normalization.feeder_keys import schema_with_feeder_key
from risco_energia_ce.normalization.schema_map import schema_for
from risco_energia_ce.normalization.trechos import build_trechos
from risco_energia_ce.product.circuit_keys import SEPARATOR
from risco_energia_ce.product.distributor_inputs import write_aggregates
from risco_energia_ce.product.distributor_quality import quality_record
from risco_energia_ce.product.region_period import competence_until
from risco_energia_ce.product.update import panel_end, replace_dir
from risco_energia_ce.profiling.columns import connect, parquet_relation, quote_literal
from risco_energia_ce.region_paths import DistributorPaths, RegionPaths
from risco_energia_ce.regions import Distributor, Region
from risco_energia_ce.validation.month_gaps import missing_months, monthly_counts

logger = logging.getLogger(__name__)


def product_connection() -> duckdb.DuckDBPyConnection:
    """Conexão do DuckDB com os limites menores da montagem de SP (ver `config.py`)."""
    return connect(PRODUCT_SP_MEMORY_LIMIT, PRODUCT_SP_THREADS)


@dataclass(frozen=True)
class RegionProductPaths:
    """Pastas e arquivos do produto de um estado: `atual/`, `novo/` e `extratos/`."""

    base: Path

    @property
    def current(self) -> Path:
        return self.base / "atual"

    @property
    def work(self) -> Path:
        return self.base / "novo"

    @property
    def extracts_dir(self) -> Path:
        return self.base / "extratos"

    def extract(self, slug: str, raw: Path) -> Path:
        return self.extracts_dir / slug / raw.name

    def panel(self, root: Path, slug: str) -> Path:
        return root / f"painel_{slug}.parquet"

    def model_trechos(self, root: Path, slug: str) -> Path:
        return root / f"trechos_modelo_{slug}.parquet"

    def circuits_geo(self, root: Path, slug: str) -> Path:
        return root / f"circuitos_geo_{slug}.parquet"

    def sheet_trechos(self, root: Path) -> Path:
        return root / "ficha_trechos.parquet"

    def sheet_circuits(self, root: Path) -> Path:
        return root / "ficha_circuitos.parquet"

    def info(self, root: Path) -> Path:
        return root / "versao.json"

    def distributor_hours(self, root: Path, slug: str) -> Path:
        return root / f"distribuidora_horas_{slug}.parquet"

    def distributor_durations(self, root: Path, slug: str) -> Path:
        return root / f"distribuidora_duracoes_{slug}.parquet"

    def distributor_quality(self, root: Path, slug: str) -> Path:
        return root / f"distribuidora_qualidade_{slug}.json"


@dataclass(frozen=True)
class ProductVersion:
    data_until: date
    missing: dict[str, tuple[date, ...]]  # meses sem dado medidos nos trechos do produto
    files: dict[str, str]  # ano → arquivo nacional da ANEEL usado


def write_product_version(path: Path, version: ProductVersion) -> None:
    """Grava `versao.json`: "dados até", meses sem dado por distribuidora e arquivos usados."""
    payload = {
        "dados_ate": version.data_until.isoformat(),
        "meses_sem_dado": {
            slug: [m.isoformat() for m in months]
            for slug, months in sorted(version.missing.items())
        },
        "arquivos": dict(sorted(version.files.items())),
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )


def load_product_version(paths: RegionProductPaths) -> ProductVersion:
    """Lê `atual/versao.json`; sem ele, `MissingInputError` com o comando que o cria."""
    path = paths.info(paths.current)
    if not path.exists():
        raise MissingInputError(f"{path} ausente: rode `risco product rebuild --state sp`.")
    data = json.loads(path.read_text(encoding="utf-8"))
    return ProductVersion(
        date.fromisoformat(data["dados_ate"]),
        {s: tuple(date.fromisoformat(m) for m in ms) for s, ms in data["meses_sem_dado"].items()},
        dict(data["arquivos"]),
    )


def write_distributor_inputs(
    con: duckdb.DuckDBPyConnection,
    trechos: Path,
    per_year: Mapping[str, Mapping[str, int]],
    paths: RegionProductPaths,
    root: Path,
    slug: str,
    ibge_prefix: str,
    snapshot: date | None,
) -> dict[str, int]:
    """Agregados e registro de qualidade da página da distribuidora; devolve as linhas.

    Lê os trechos completos (todas as classes, também os sem circuito único), por isso roda
    antes de eles serem apagados.
    """
    rows = write_aggregates(
        con, [trechos], paths.distributor_hours(root, slug), paths.distributor_durations(root, slug)
    )
    quality = quality_record(
        con, [trechos], per_year, ibge_prefix, snapshot, DISTRIBUTOR_SERIES_FIRST_YEAR
    )
    paths.distributor_quality(root, slug).write_text(
        json.dumps(quality, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
        newline="\n",
    )
    return rows


def load_distributor_quality(paths: RegionProductPaths, slug: str) -> dict[str, Any]:
    """Lê o registro de qualidade da distribuidora em `atual/`."""
    path = paths.distributor_quality(paths.current, slug)
    if not path.exists():
        raise MissingInputError(f"{path} ausente: rode `risco product rebuild --state sp`.")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def history_and_recent(
    con: duckdb.DuckDBPyConnection, history: Path, recent: Path, first_recent_year: int, out: Path
) -> None:
    """Trechos da pesquisa antes de `first_recent_year` mais os trechos novos."""
    con.execute(
        f"""COPY (
            SELECT * FROM {parquet_relation(history)} WHERE ano < {int(first_recent_year)}
            UNION ALL BY NAME
            SELECT * FROM {parquet_relation(recent)}
        ) TO {quote_literal(out.as_posix())} (FORMAT parquet)"""
    )


def write_sheet_inputs(
    con: duckdb.DuckDBPyConnection,
    model_trechos: Mapping[str, Path],
    circuits_geo: Mapping[str, Path],
    trechos_out: Path,
    circuits_out: Path,
) -> None:
    """Trechos e circuitos de todas as distribuidoras com a chave `distribuidora|código`."""

    def union(paths: Mapping[str, Path], key: str) -> str:
        return " UNION ALL BY NAME ".join(
            f"SELECT {quote_literal(slug)} AS distribuidora, "
            f"{quote_literal(slug + SEPARATOR)} || {key} AS {key}, * EXCLUDE ({key}) "
            f"FROM {parquet_relation(path)}"
            for slug, path in paths.items()
        )

    con.execute(
        f"COPY ({union(model_trechos, 'alimentador')}) "
        f"TO {quote_literal(trechos_out.as_posix())} (FORMAT parquet)"
    )
    con.execute(
        f"COPY ({union(circuits_geo, 'CTMT')} ORDER BY CTMT) "
        f"TO {quote_literal(circuits_out.as_posix())} (FORMAT parquet)"
    )


def remove_stale_extracts(
    paths: RegionProductPaths, region: Region, raw_by_year: Mapping[int, Path]
) -> list[Path]:
    """Apaga os extratos de versões que a rotina já trocou; devolve o que saiu."""
    keep = {raw.name for raw in raw_by_year.values()}
    removed = []
    for d in region.distributors:
        folder = paths.extracts_dir / d.slug
        if not folder.exists():
            continue
        for old in sorted(folder.glob("*.parquet")):
            if old.name not in keep:
                old.unlink()
                removed.append(old)
    return removed


def _extracts(
    con: duckdb.DuckDBPyConnection,
    region: Region,
    raw_by_year: Mapping[int, Path],
    paths: RegionProductPaths,
) -> dict[str, dict[int, Path]]:
    out: dict[str, dict[int, Path]] = {}
    for d in region.distributors:
        out[d.slug] = {}
        for year, raw in sorted(raw_by_year.items()):
            target = paths.extract(d.slug, raw)
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                counts = extract_distributor(con, raw, target, d.cnpj)
                logger.info(
                    "region_product.extract slug=%s year=%d %s", d.slug, year, asdict(counts)
                )
            out[d.slug][year] = target
    return out


def _distributor_product(
    con: duckdb.DuckDBPyConnection,
    d: Distributor,
    dp: DistributorPaths,
    extracts: Mapping[int, Path],
    paths: RegionProductPaths,
    rules: Sequence[JoinRule],
    start: date,
    end: date,
    ibge_prefix: str,
    snapshot: date | None,
) -> tuple[date, ...]:
    """Trechos, casamento, trechos do modelo, rede, painel e entradas da página de uma
    distribuidora em `paths.work`; devolve os meses sem dado dela."""
    work = paths.work
    years = sorted(extracts)
    recent = work / f"trechos_recentes_{d.slug}.parquet"
    build_trechos(
        con,
        [(schema_with_feeder_key(schema_for(y), d.feeder_key), extracts[y]) for y in years],
        recent,
    )
    trechos = work / f"trechos_{d.slug}.parquet"
    history_and_recent(con, dp.trechos, recent, years[0], trechos)
    # Meses sem dado (D-051) medidos de novo a cada versão, até o último mês publicado
    # por todas: um mês novo sem dado sai do período da ficha e do treino.
    missing = tuple(missing_months(monthly_counts(con, trechos, start, end)))
    audit = work / f"juncao_{d.slug}.parquet"
    build_join_audit(con, trechos, dp.circuits, audit, BDGD_REFERENCE_YEAR, rules)
    model_trechos, geo = paths.model_trechos(work, d.slug), paths.circuits_geo(work, d.slug)
    counts = write_model_inputs(con, trechos, audit, dp.shapes, dp.consumers, model_trechos, geo)
    panel = build_panel(
        con, [model_trechos], dp.circuits, geo, paths.panel(work, d.slug), start, end
    )
    page_rows = write_distributor_inputs(
        con, trechos, counts["trechos"]["por_ano"], paths, work, d.slug, ibge_prefix, snapshot
    )
    for intermediate in (recent, trechos, audit):
        intermediate.unlink()
    logger.info(
        "region_product.distributor slug=%s kept=%s panel_rows=%s missing=%s page_rows=%s",
        d.slug,
        counts["trechos"]["total"]["mantidos"],
        panel.get("linhas"),
        [m.isoformat() for m in missing],
        page_rows,
    )
    return missing


def rebuild_region_product(
    con: duckdb.DuckDBPyConnection,
    region: Region,
    research: RegionPaths,
    raw_by_year: Mapping[int, Path],
    paths: RegionProductPaths,
    rules: Sequence[JoinRule],
    today: date,
    snapshot: date | None = None,
) -> ProductVersion:
    """Monta os dados do produto do estado; devolve "dados até" e os meses sem dado.

    `snapshot`: a data do retrato do arquivo mais recente da ANEEL, para o atraso de
    publicação da página da distribuidora (`None` se não for conhecida).
    """
    extracts = _extracts(con, region, raw_by_year, paths)
    years = sorted(raw_by_year)
    data_until = min(
        competence_until(con, [extracts[d.slug][years[-1]] for d in region.distributors]),
        today - timedelta(days=1),
    )
    work = paths.work
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    start = date.fromisoformat(PANEL_WINDOW[0])
    missing: dict[str, tuple[date, ...]] = {}
    for d in region.distributors:
        # Uma conexão por distribuidora: fechar libera as tabelas temporárias do casamento e
        # dos trechos (milhões de linhas). Com uma conexão só, elas ficavam na memória durante
        # a distribuidora seguinte e o DuckDB as despejava no disco: em 2026-12-16 o C: caiu
        # de 7,7 para 2,8 GB livres já na segunda distribuidora.
        dcon = product_connection()
        try:
            missing[d.slug] = _distributor_product(
                dcon,
                d,
                research.distributor(d.slug),
                extracts[d.slug],
                paths,
                rules,
                start,
                panel_end(data_until),
                region.ibge_prefix,
                snapshot,
            )
        finally:
            dcon.close()
    write_sheet_inputs(
        con,
        {d.slug: paths.model_trechos(work, d.slug) for d in region.distributors},
        {d.slug: paths.circuits_geo(work, d.slug) for d in region.distributors},
        paths.sheet_trechos(work),
        paths.sheet_circuits(work),
    )
    version = ProductVersion(data_until, missing, {str(y): raw_by_year[y].name for y in years})
    write_product_version(paths.info(work), version)
    replace_dir(work, paths.current)
    for old in remove_stale_extracts(paths, region, raw_by_year):
        logger.info("region_product.removed_old_extract path=%s", old)
    logger.info(
        "region_product.rebuilt state=%s data_until=%s missing=%s", region.code, data_until, missing
    )
    return version
