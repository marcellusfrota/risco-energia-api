"""Manifesto de fontes de um estado novo (ex.: `config/sources_sp.yaml`), por distribuidora."""

from pathlib import Path

from risco_energia_ce import __version__
from risco_energia_ce.sources.http import utc_now_iso
from risco_energia_ce.sources.manifest import load_manifest, write_manifest
from risco_energia_ce.sources.models import SourceEntry, SourcesManifest


def upsert_source(path: Path, entry: SourceEntry, disk_budget_bytes: int) -> SourcesManifest:
    """Grava `entry`, trocando a de mesmo `source_id` e mantendo as outras, em ordem."""
    current = load_manifest(path).sources if path.exists() else []
    sources = sorted(
        [s for s in current if s.source_id != entry.source_id] + [entry],
        key=lambda s: s.source_id,
    )
    manifest = SourcesManifest(
        generated_at=utc_now_iso(),
        tool_version=__version__,
        disk_budget_bytes=disk_budget_bytes,
        sources=sources,
    )
    write_manifest(manifest, path)
    return manifest
