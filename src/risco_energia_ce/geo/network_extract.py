"""Extração compacta da rede de uma distribuidora (Fase 2, desenho §5, etapa 3).

O `.gdb.zip` da BDGD sai do disco depois da extração (decisão "Uma por vez", D-045). Por isso
fica aqui tudo o que a auditoria e o modelo usam da rede, em arquivos pequenos:
- circuitos (CTMT, com segmentos, conjunto e transformadores), por `build_circuit_table`;
- unidades consumidoras por circuito (UCBT_tab e UCMT_tab, só contagens);
- forma de cada circuito a partir dos segmentos (SSDMT): comprimento e envoltória convexa,
  que entram no J1 (`modeling/horizons.FIRST_DAY_COLUMNS`); a envoltória vai também em GPKG.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from risco_energia_ce.errors import DataSchemaError, DownloadIntegrityError
from risco_energia_ce.geo.circuits import (
    SOURCE_CRS,
    circuit_shapes,
    consumers_per_circuit,
    read_layer,
)
from risco_energia_ce.ingestion.bdgd import build_circuit_table
from risco_energia_ce.ingestion.download import sha256_file

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class NetworkOutputs:
    circuits: Path
    consumers: Path
    shapes: Path
    hulls: Path

    def all(self) -> tuple[Path, ...]:
        return (self.circuits, self.consumers, self.shapes, self.hulls)


@dataclass(frozen=True)
class NetworkCounts:
    circuits: int
    circuits_with_segments: int
    shapes: int
    consumers_total: int
    circuits_with_consumers: int
    output_bytes: int
    shapes_without_circuit: int
    segments_without_circuit: int


def drop_orphan_shapes[F: pd.DataFrame](shapes: F, circuit_ids: set[str]) -> tuple[F, int, int]:
    """Tira as formas de CTMT que a camada CTMT não tem; devolve quantas e quantos segmentos.

    Na CPFL Paulista 2025-12-31, 22 códigos da SSDMT (227 segmentos de uns 5 m) não estão na
    CTMT. Sem circuito, eles não entram na junção nem no J1.
    """
    orphan = ~shapes["CTMT"].isin(circuit_ids)
    return shapes[~orphan], int(orphan.sum()), int(shapes.loc[orphan, "n_segmentos"].sum())


def extract_network(gdb_zip: Path, out: NetworkOutputs, metric_crs: str) -> NetworkCounts:
    """Lê camada por camada, só as colunas usadas, e grava as quatro saídas."""
    n_circuits = build_circuit_table(gdb_zip, out.circuits)
    ucs = consumers_per_circuit(gdb_zip)
    out.consumers.parent.mkdir(parents=True, exist_ok=True)
    ucs.to_parquet(out.consumers, index=False)
    segments = read_layer(gdb_zip, "SSDMT", ["CTMT"])
    shapes = circuit_shapes(segments.to_crs(metric_crs))
    del segments
    circuit_ids = set(pd.read_parquet(out.circuits, columns=["COD_ID"])["COD_ID"])
    shapes, orphan_shapes, orphan_segments = drop_orphan_shapes(shapes, circuit_ids)
    pd.DataFrame(shapes.drop(columns="geometry")).to_parquet(out.shapes, index=False)
    shapes.to_crs(SOURCE_CRS).to_file(
        out.hulls, layer="envoltorias", driver="GPKG", engine="pyogrio"
    )
    circuits = pd.read_parquet(out.circuits, columns=["n_segmentos"])
    counts = NetworkCounts(
        circuits=n_circuits,
        circuits_with_segments=int((circuits["n_segmentos"] > 0).sum()),
        shapes=len(shapes),
        consumers_total=int(ucs["uc_total"].sum()),
        circuits_with_consumers=int((ucs["uc_total"] > 0).sum()),
        output_bytes=sum(p.stat().st_size for p in out.all()),
        shapes_without_circuit=orphan_shapes,
        segments_without_circuit=orphan_segments,
    )
    logger.info("network.extracted zip=%s counts=%s", gdb_zip.name, counts)
    return counts


def verify_outputs(out: NetworkOutputs) -> None:
    """Saídas presentes, não vazias e coerentes; senão, o `.zip` não pode sair."""
    for path in out.all():
        if not path.exists() or path.stat().st_size == 0:
            raise DataSchemaError(f"Saída da rede ausente ou vazia: {path}")
    circuits = pd.read_parquet(out.circuits, columns=["COD_ID"])
    if circuits.empty or circuits["COD_ID"].duplicated().any():
        raise DataSchemaError(f"{out.circuits.name}: COD_ID vazio ou repetido.")
    if pd.read_parquet(out.consumers).empty:
        raise DataSchemaError(f"{out.consumers.name}: sem unidades consumidoras.")
    if len(pd.read_parquet(out.shapes)) > len(circuits):
        raise DataSchemaError(f"{out.shapes.name}: mais formas que circuitos.")


def remove_archive(archive: Path, expected_sha256: str, out: NetworkOutputs) -> int:
    """Apaga o `.gdb.zip` só com as saídas conferidas e o sha256 igual ao do registro."""
    verify_outputs(out)
    actual = sha256_file(archive)
    if actual != expected_sha256:
        raise DownloadIntegrityError(
            f"{archive.name}: sha256 {actual} difere do registro {expected_sha256}; "
            "o arquivo não foi apagado."
        )
    size = archive.stat().st_size
    archive.unlink()
    logger.info("network.archive_removed path=%s bytes=%d", archive, size)
    return size
