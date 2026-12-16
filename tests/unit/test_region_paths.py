"""Caminhos por estado: SP grava em subpastas e relatórios com prefixo; nada colide com o CE."""

from risco_energia_ce.config import INTERIM_DIR, PROCESSED_DIR, REPORTS_DIR
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import SP


def test_sp_paths_live_in_state_folders() -> None:
    paths = RegionPaths(SP)
    enel = paths.distributor("enel_sp")
    assert enel.trechos == INTERIM_DIR / "sp" / "trechos_enel_sp.parquet"
    assert enel.extract(2018) == INTERIM_DIR / "sp" / "interrupcoes_enel_sp_2018.parquet"
    assert enel.circuits == (
        PROCESSED_DIR / "sp" / "enel_sp" / "bdgd_ctmt_enel_sp_2025-12-31.parquet"
    )
    assert enel.report("juncao") == REPORTS_DIR / "sp_enel_sp_juncao.json"
    assert paths.report("f0_viabilidade", "md") == REPORTS_DIR / "sp_f0_viabilidade.md"
    assert paths.sources_manifest.name == "sources_sp.yaml"
    assert paths.municipalities.name == "municipios_sp.json"


def test_sp_model_paths() -> None:
    enel = RegionPaths(SP).distributor("enel_sp")
    assert enel.model_trechos == INTERIM_DIR / "sp" / "trechos_modelo_enel_sp.parquet"
    assert enel.circuits_geo == PROCESSED_DIR / "sp" / "enel_sp" / "circuitos_geo_enel_sp.parquet"
    assert enel.panel == (PROCESSED_DIR / "sp" / "enel_sp" / "painel_circuito_dia_enel_sp.parquet")
