"""Remoção do .zip só com saídas conferidas e sha256 igual ao registro (arquivos sintéticos)."""

from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.errors import DataSchemaError, DownloadIntegrityError
from risco_energia_ce.geo.network_extract import (
    NetworkOutputs,
    drop_orphan_shapes,
    remove_archive,
    verify_outputs,
)
from risco_energia_ce.ingestion.download import sha256_file


def _outputs(tmp_path: Path, duplicate: bool = False) -> NetworkOutputs:
    out = NetworkOutputs(
        circuits=tmp_path / "ctmt.parquet",
        consumers=tmp_path / "uc.parquet",
        shapes=tmp_path / "forma.parquet",
        hulls=tmp_path / "env.gpkg",
    )
    codes = ["A", "A"] if duplicate else ["A", "B"]
    pd.DataFrame({"COD_ID": codes, "n_segmentos": [3, 0]}).to_parquet(out.circuits)
    pd.DataFrame({"CTMT": ["A"], "uc_total": [10]}).to_parquet(out.consumers)
    pd.DataFrame({"CTMT": ["A"], "comprimento_km": [1.0]}).to_parquet(out.shapes)
    out.hulls.write_bytes(b"gpkg")
    return out


def test_verify_outputs_rejects_duplicate_circuits(tmp_path: Path) -> None:
    verify_outputs(_outputs(tmp_path))
    with pytest.raises(DataSchemaError, match="COD_ID"):
        verify_outputs(_outputs(tmp_path, duplicate=True))


def test_remove_archive_checks_sha_and_outputs(tmp_path: Path) -> None:
    out = _outputs(tmp_path)
    archive = tmp_path / "bdgd.gdb.zip"
    archive.write_bytes(b"conteudo")
    with pytest.raises(DownloadIntegrityError):
        remove_archive(archive, "0" * 64, out)
    assert archive.exists()

    out.shapes.unlink()
    with pytest.raises(DataSchemaError):
        remove_archive(archive, sha256_file(archive), out)
    assert archive.exists()

    out = _outputs(tmp_path)
    assert remove_archive(archive, sha256_file(archive), out) == len(b"conteudo")
    assert not archive.exists()


def test_shapes_without_circuit_are_dropped_and_counted() -> None:
    # CPFL Paulista 2025-12-31: 22 CTMT da SSDMT (227 segmentos de ~5 m) não estão na CTMT.
    shapes = pd.DataFrame(
        {"CTMT": ["A", "X", "B"], "n_segmentos": [3, 2, 1], "comprimento_km": [1.0, 0.01, 2.0]}
    )
    kept, orphans, orphan_segments = drop_orphan_shapes(shapes, {"A", "B", "C"})
    assert list(kept["CTMT"]) == ["A", "B"]
    assert (orphans, orphan_segments) == (1, 2)
