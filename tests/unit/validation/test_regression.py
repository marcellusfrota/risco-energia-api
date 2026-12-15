"""Regressão do Ceará: cópia de referência e comparação de JSON e tabelas (dados sintéticos)."""

import json
from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.errors import RegressionError
from risco_energia_ce.validation.regression import (
    DIFFERENT,
    EQUAL,
    EQUAL_WITHIN_TOLERANCE,
    MISSING,
    compare_artifact,
    compare_frames,
    copy_reference,
    regression_passed,
    run_regression,
)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_copy_reference_keeps_relative_paths_and_refuses_overwrite(tmp_path: Path) -> None:
    project, ref = tmp_path / "proj", tmp_path / "ref"
    _write_json(project / "reports" / "a.json", {"x": 1})
    (project / "data").mkdir(parents=True)
    pd.DataFrame({"k": [1, 2]}).to_parquet(project / "data" / "t.parquet")

    listing = copy_reference(project, ref, ("reports/a.json", "data/t.parquet"))

    assert [item["arquivo"] for item in listing] == ["reports/a.json", "data/t.parquet"]
    assert (ref / "data" / "t.parquet").exists()
    assert all(len(item["sha256"]) == 64 for item in listing)
    with pytest.raises(RegressionError, match="não é sobrescrita"):
        copy_reference(project, ref, ("reports/a.json",))


def test_copy_reference_requires_every_artifact(tmp_path: Path) -> None:
    with pytest.raises(RegressionError, match="ausentes"):
        copy_reference(tmp_path / "proj", tmp_path / "ref", ("reports/nao_existe.json",))


def test_compare_frames_ignores_row_order() -> None:
    a = pd.DataFrame({"id": ["b", "a"], "v": [2, 1], "x": [0.5, 0.25]})
    b = pd.DataFrame({"id": ["a", "b"], "v": [1, 2], "x": [0.25, 0.5]})
    assert compare_frames(a, b) == (EQUAL, "")


def test_compare_frames_tolerates_only_last_digits_of_floats() -> None:
    a = pd.DataFrame({"id": ["a"], "x": [1.0]})
    assert compare_frames(a, pd.DataFrame({"id": ["a"], "x": [1.0 + 1e-12]}))[0] == (
        EQUAL_WITHIN_TOLERANCE
    )
    assert compare_frames(a, pd.DataFrame({"id": ["a"], "x": [1.0001]}))[0] == DIFFERENT


def test_compare_frames_flags_columns_types_rows_and_values() -> None:
    a = pd.DataFrame({"id": ["a", "b"], "v": [1, 2]})
    assert compare_frames(a, a.rename(columns={"v": "w"}))[0] == DIFFERENT
    assert compare_frames(a, a.astype({"v": "float64"}))[0] == DIFFERENT
    assert compare_frames(a, a.head(1))[0] == DIFFERENT
    assert compare_frames(a, a.assign(v=[1, 3]))[0] == DIFFERENT


def test_compare_artifact_json_and_missing(tmp_path: Path) -> None:
    ref, new = tmp_path / "ref", tmp_path / "new"
    _write_json(ref / "r.json", {"a": [1, 2.0], "b": {"c": "x"}})
    _write_json(new / "r.json", {"a": [1, 2.0 + 1e-13], "b": {"c": "x"}})
    assert compare_artifact(ref, new, "r.json").status == EQUAL_WITHIN_TOLERANCE

    _write_json(new / "r.json", {"a": [1, 2.0], "b": {"c": "y"}})
    diff = compare_artifact(ref, new, "r.json")
    assert diff.status == DIFFERENT
    assert "$.b.c" in diff.detail
    assert compare_artifact(ref, new, "falta.json").status == MISSING


def test_run_regression_passes_only_without_differences(tmp_path: Path) -> None:
    ref, new = tmp_path / "ref", tmp_path / "new"
    for root in (ref, new):
        _write_json(root / "r.json", {"a": 1})
    assert regression_passed(run_regression(ref, new, ("r.json",)))
    assert not regression_passed(run_regression(ref, new, ("r.json", "falta.json")))
