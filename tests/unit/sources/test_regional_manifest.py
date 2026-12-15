"""Manifesto do estado: uma entrada por source_id, ordenada, sem apagar as outras."""

from pathlib import Path

from risco_energia_ce.sources.manifest import load_manifest
from risco_energia_ce.sources.models import Evidence, SourceEntry
from risco_energia_ce.sources.regional_manifest import upsert_source


def _entry(source_id: str, title: str) -> SourceEntry:
    return SourceEntry(
        source_id=source_id,
        title=title,
        catalog="arcgis_hub",
        catalog_url="https://exemplo.invalido/",
        license=None,
        discovery_method="teste",
        evidence=Evidence.DOCUMENTED,
    )


def test_upsert_replaces_same_source_and_keeps_others(tmp_path: Path) -> None:
    path = tmp_path / "sources_sp.yaml"
    upsert_source(path, _entry("aneel_bdgd_b", "B1"), 6_000)
    upsert_source(path, _entry("aneel_bdgd_a", "A1"), 6_000)
    upsert_source(path, _entry("aneel_bdgd_b", "B2"), 6_000)

    manifest = load_manifest(path)
    assert [(s.source_id, s.title) for s in manifest.sources] == [
        ("aneel_bdgd_a", "A1"),
        ("aneel_bdgd_b", "B2"),
    ]
    assert manifest.disk_budget_bytes == 6_000
