"""Rotina diária do produto (D-036): versões do catálogo, estado, trava e troca de pastas.

A rotina compara o catálogo da ANEEL com o estado salvo, baixa só os anos que mudaram e
regenera o site. Este módulo guarda a lógica testável sem rede; o `cli.py` orquestra.
"""

import json
import logging
import os
import re
import shutil
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.errors import (
    CatalogFormatError,
    DataSchemaError,
    RiscoEnergiaError,
    SnapshotRejectedError,
)
from risco_energia_ce.ingestion.download import DownloadRecord
from risco_energia_ce.sources.discover import is_dictionary, resource_year
from risco_energia_ce.sources.models import CatalogResource, SourcesManifest
from risco_energia_ce.validation.raw_snapshot import SnapshotCheck, check_annual_file

logger = logging.getLogger(__name__)

ANEEL_SOURCE = "aneel_interrupcoes"
_STAMP_RE = re.compile(r"\D")


class UpdateInProgressError(RiscoEnergiaError):
    """Outra execução da rotina está em andamento."""


@dataclass(frozen=True)
class SourceVersion:
    """O arquivo Parquet de um ano, como o catálogo o descreve hoje."""

    year: int
    url: str
    size_bytes: int | None
    last_modified: str | None


@dataclass(frozen=True)
class YearState:
    """A versão de um ano que o produto usa: arquivo bruto, extrato e procedência."""

    year: int
    url: str
    size_bytes: int | None
    last_modified: str | None
    sha256: str
    raw_path: str  # relativo à raiz do projeto
    extract_path: str  # relativo à raiz do projeto


@dataclass(frozen=True)
class UpdatePlan:
    changed: tuple[int, ...]  # anos incorporados com versão nova
    new_years: tuple[int, ...]  # anos além dos conhecidos: esquema a conferir
    missing: tuple[int, ...]  # anos conhecidos que sumiram do catálogo


def catalog_versions(resources: Iterable[CatalogResource]) -> dict[int, SourceVersion]:
    """O Parquet de cada ano no catálogo (a ANEEL publica cada ano em Parquet e em ZIP)."""
    found: dict[int, SourceVersion] = {}
    for r in resources:
        year = resource_year(r.name)
        if r.format != "PARQUET" or is_dictionary(r) or year is None:
            continue
        if year in found:
            raise CatalogFormatError(f"Dois arquivos Parquet de {year} no catálogo da ANEEL.")
        found[year] = SourceVersion(year, r.url, r.size_bytes, r.last_modified)
    return found


def is_same_version(state: YearState, version: SourceVersion) -> bool:
    """Mesma versão quando o tamanho é igual.

    A data do catálogo não serve: em 12/11/2026 a ANEEL republicou todos os anos, de 2017
    a 2026, com minutos de diferença (`config/sources.yaml`), e a data mudou sem o conteúdo
    mudar. O tamanho muda quando entram meses ou correções. Sem tamanho no catálogo, a
    data decide.
    """
    if version.size_bytes is not None and state.size_bytes is not None:
        return version.size_bytes == state.size_bytes
    return version.last_modified == state.last_modified


def plan_update(
    state: dict[int, YearState], catalog: dict[int, SourceVersion], years: Sequence[int]
) -> UpdatePlan:
    """Compara o catálogo com o estado: o que baixar, o que avisar."""
    changed = tuple(
        y
        for y in years
        if y in catalog and (y not in state or not is_same_version(state[y], catalog[y]))
    )
    new_years = tuple(sorted(y for y in catalog if y > max(years)))
    missing = tuple(y for y in years if y not in catalog)
    return UpdatePlan(changed, new_years, missing)


def version_filename(version: SourceVersion) -> str:
    """Nome único por versão, para nunca emendar um download parcial de outra versão."""
    stamp = _STAMP_RE.sub("", version.last_modified or "")[:14] or "semdata"
    size = version.size_bytes if version.size_bytes is not None else "semtamanho"
    return f"interrupcoes_{version.year}_{stamp}_{size}.parquet"


def panel_end(last_day: date) -> date:
    """Fim exclusivo do painel: o dia seguinte ao último dia publicado."""
    return last_day + timedelta(days=1)


def load_state(path: Path) -> dict[int, YearState]:
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {int(y): YearState(**v) for y, v in raw["anos"].items()}


def snapshot_of(raw: Path, candidates: Sequence[tuple[int | None, str | None]]) -> date | None:
    """Data do retrato de `raw`: a do primeiro candidato (tamanho, last_modified) do mesmo tamanho.

    O tamanho identifica a versão (como em `is_same_version`); o `estado.json` pode ter ficado
    para trás do arquivo em disco, então quem chama passa o estado e o manifesto, nessa ordem.
    """
    size = raw.stat().st_size
    for candidate_size, last_modified in candidates:
        if candidate_size == size and last_modified:
            return date.fromisoformat(last_modified[:10])
    return None


def snapshot_from_state(
    raw: Path, entry: YearState, candidates: Sequence[tuple[int | None, str | None]]
) -> date | None:
    """Data do retrato do ano de `entry`, com ou sem o arquivo nacional em disco.

    Na nuvem o arquivo só é baixado quando muda; sem ele, vale a data do estado, que é a da
    versão de onde os extratos saíram. Com ele, vale a regra do tamanho (`snapshot_of`).
    """
    if raw.exists():
        return snapshot_of(raw, [(entry.size_bytes, entry.last_modified), *candidates])
    return date.fromisoformat(entry.last_modified[:10]) if entry.last_modified else None


def save_state(state: dict[int, YearState], path: Path) -> None:
    body = {"anos": {str(y): asdict(state[y]) for y in sorted(state)}}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def append_run(record: dict[str, Any], path: Path) -> None:
    """Uma linha JSON por execução, para acompanhar a rotina ao longo do tempo."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def last_run(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else None


class UpdateLock:
    """Impede duas execuções ao mesmo tempo. Uma trava mais velha que `stale_after` é de
    uma execução que morreu sem apagá-la, e é substituída."""

    def __init__(self, path: Path, stale_after: timedelta, now: datetime | None = None) -> None:
        self.path = path
        self.stale_after = stale_after
        self.now = now or datetime.now(UTC)

    def __enter__(self) -> "UpdateLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            started = datetime.fromisoformat(self.path.read_text(encoding="utf-8").split()[1])
            if self.now - started < self.stale_after:
                raise UpdateInProgressError(
                    f"Outra execução começou em {started:%Y-%m-%d %H:%M} UTC ({self.path})."
                )
            logger.warning("update.lock_stale started=%s", started.isoformat())
            self.path.unlink()
        with self.path.open("x", encoding="utf-8") as handle:
            handle.write(f"{os.getpid()} {self.now.isoformat()}\n")
        return self

    def __exit__(self, *exc: object) -> None:
        self.path.unlink(missing_ok=True)


def replace_dir(new: Path, final: Path) -> None:
    """Troca `final` por `new`. A pasta antiga só sai depois que a nova está no lugar."""
    old = final.with_name(final.name + ".anterior")
    if old.exists():
        shutil.rmtree(old)
    if final.exists():
        final.rename(old)
    new.rename(final)
    if old.exists():
        shutil.rmtree(old)


def relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def bootstrap_state(
    manifest: SourcesManifest,
    records: dict[str, DownloadRecord],
    years: Sequence[int],
    extract_path: Callable[[int], Path],
    root: Path,
) -> dict[int, YearState]:
    """Estado inicial: as versões que a pesquisa já baixou e extraiu (só leitura).

    Evita baixar de novo arquivos que já estão no disco. Quando o catálogo mudar, a rotina
    baixa a versão nova na pasta do produto e os arquivos da pesquisa ficam intocados.
    """
    source = next((s for s in manifest.sources if s.source_id == ANEEL_SOURCE), None)
    if source is None:
        raise DataSchemaError(f"Manifesto sem a fonte {ANEEL_SOURCE}: rode `discover-sources`.")
    state: dict[int, YearState] = {}
    for year in years:
        resource = next(
            (r for r in source.resources if r.year == year and r.format == "PARQUET"), None
        )
        record = records.get(resource.resource_id) if resource else None
        extract = extract_path(year)
        if resource is None or record is None or not extract.exists():
            raise DataSchemaError(
                f"Sem o download ou o extrato de {year} da pesquisa: rode `download` e "
                "`extract-interruptions` antes da primeira execução da rotina."
            )
        state[year] = YearState(
            year=year,
            url=resource.url,
            size_bytes=record.size_bytes,
            last_modified=resource.last_modified,
            sha256=record.sha256,
            raw_path=record.path,
            extract_path=relative(extract, root),
        )
    return state


def superseded_files(state: dict[int, YearState], raw_dir: Path, root: Path) -> list[Path]:
    """Versões antigas baixadas pela rotina que o estado não usa mais (só em `raw_dir`)."""
    in_use = {(root / s.raw_path).resolve() for s in state.values()}
    if not raw_dir.exists():
        return []
    return sorted(p for p in raw_dir.glob("interrupcoes_*.parquet") if p.resolve() not in in_use)


def ensure_usable_snapshot(con: duckdb.DuckDBPyConnection, raw: Path, year: int) -> SnapshotCheck:
    """Confere o arquivo baixado antes de extrair (pendência de 2026-12-15).

    Em 2026-12-14 o catálogo serviu um arquivo de 2026 com 2.187 bytes, sem linhas e com o
    leiaute de 2025; a rotina parou no site (código 3). Agora o ano fica na versão anterior.
    """
    check = check_annual_file(con, raw, year)
    if not check.usable:
        missing = ", ".join(check.missing_columns) or "nenhuma"
        raise SnapshotRejectedError(
            f"Arquivo de {year} recusado ({raw.name}): {check.rows} linhas; colunas "
            f"ausentes: {missing}. A versão anterior continua em uso."
        )
    return check
