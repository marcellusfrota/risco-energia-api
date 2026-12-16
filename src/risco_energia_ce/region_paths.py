"""Caminhos dos artefatos por estado e distribuidora (D-045, desenho §4.2).

O Ceará mantém os caminhos de `config.py`. Os outros estados gravam em subpastas próprias,
e os relatórios levam o prefixo do estado (`sp_`).
"""

from dataclasses import dataclass
from pathlib import Path

from risco_energia_ce.config import (
    BDGD_SELECTED_DATES,
    CONFIG_DIR,
    INTERIM_DIR,
    PROCESSED_DIR,
    RAW_DIR,
    REPORTS_DIR,
)
from risco_energia_ce.regions import Region


@dataclass(frozen=True)
class DistributorPaths:
    region_code: str
    slug: str

    @property
    def interim_dir(self) -> Path:
        return INTERIM_DIR / self.region_code

    def extract(self, year: int) -> Path:
        return self.interim_dir / f"interrupcoes_{self.slug}_{year}.parquet"

    @property
    def trechos(self) -> Path:
        return self.interim_dir / f"trechos_{self.slug}.parquet"

    @property
    def feeder_events(self) -> Path:
        return self.interim_dir / f"eventos_alimentador_{self.slug}.parquet"

    @property
    def events(self) -> Path:
        return self.interim_dir / f"eventos_{self.slug}.parquet"

    @property
    def model_trechos(self) -> Path:
        """Trechos do modelo (intermediário: sai depois do painel)."""
        return self.interim_dir / f"trechos_modelo_{self.slug}.parquet"

    @property
    def processed_dir(self) -> Path:
        return PROCESSED_DIR / self.region_code / self.slug

    @property
    def circuits(self) -> Path:
        return self.processed_dir / f"bdgd_ctmt_{self.slug}_{BDGD_SELECTED_DATES[0]}.parquet"

    @property
    def consumers(self) -> Path:
        return self.processed_dir / f"uc_por_circuito_{self.slug}.parquet"

    @property
    def shapes(self) -> Path:
        return self.processed_dir / f"circuitos_forma_{self.slug}.parquet"

    @property
    def hulls(self) -> Path:
        return self.processed_dir / f"circuitos_envoltorias_{self.slug}.gpkg"

    @property
    def join_audit(self) -> Path:
        return self.processed_dir / f"join_audit_{self.slug}.parquet"

    @property
    def circuits_geo(self) -> Path:
        return self.processed_dir / f"circuitos_geo_{self.slug}.parquet"

    @property
    def panel(self) -> Path:
        return self.processed_dir / f"painel_circuito_dia_{self.slug}.parquet"

    def report(self, name: str) -> Path:
        return REPORTS_DIR / f"{self.region_code}_{self.slug}_{name}.json"


@dataclass(frozen=True)
class RegionPaths:
    region: Region

    @property
    def interim_dir(self) -> Path:
        return INTERIM_DIR / self.region.code

    @property
    def processed_dir(self) -> Path:
        return PROCESSED_DIR / self.region.code

    @property
    def sources_manifest(self) -> Path:
        return CONFIG_DIR / f"sources_{self.region.code}.yaml"

    @property
    def downloads_record(self) -> Path:
        return CONFIG_DIR / f"downloads_{self.region.code}.yaml"

    @property
    def municipalities(self) -> Path:
        return RAW_DIR / "ibge" / f"municipios_{self.region.code}.json"

    @property
    def circuits_municipality(self) -> Path:
        return self.processed_dir / "circuitos_municipio.parquet"

    @property
    def served_municipalities(self) -> Path:
        return self.processed_dir / "municipios_atendidos.parquet"

    def report(self, name: str, suffix: str = "json") -> Path:
        return REPORTS_DIR / f"{self.region.code}_{name}.{suffix}"

    def distributor(self, slug: str) -> DistributorPaths:
        return DistributorPaths(self.region.code, self.region.distributor(slug).slug)
