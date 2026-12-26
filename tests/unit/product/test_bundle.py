"""Arquivos que a rotina na nuvem leva e traz: caminhos relativos, sem repetição e completos."""

from pathlib import Path

import pytest

from risco_energia_ce.config import PRODUCT_FITS_DIR, PRODUCT_STATE, PROJECT_ROOT, VITRINE_FILE
from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.product import bundle
from risco_energia_ce.product.bundle import GROUPS, bundle_files, product_bundle
from risco_energia_ce.product.update import YearState


def _write(root: Path, name: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def _state() -> dict[int, YearState]:
    return {
        y: YearState(
            y, "u", 5, "2026-12-14", "s", f"data/raw/aneel_{y}.parquet", f"data/ext/ce_{y}.parquet"
        )
        for y in (2025, 2026)
    }


def test_paths_are_relative_posix_and_sorted(tmp_path: Path) -> None:
    b, a = _write(tmp_path, "data/b.parquet"), _write(tmp_path, "data/a.parquet")
    assert bundle_files(tmp_path, {"estado": [b, a]}) == {
        "estado": ("data/a.parquet", "data/b.parquet")
    }


def test_missing_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(MissingInputError, match=r"data/a\.parquet"):
        bundle_files(tmp_path, {"estado": [tmp_path / "data" / "a.parquet"]})


def test_a_file_enters_only_the_first_group_that_needs_it(tmp_path: Path) -> None:
    a, b = _write(tmp_path, "a"), _write(tmp_path, "b")
    assert bundle_files(tmp_path, {"publicacao": [a], "remontagem": [a, b]}) == {
        "publicacao": ("a",),
        "remontagem": ("b",),
    }


def test_only_the_wanted_groups_are_checked_and_no_file_changes_group(tmp_path: Path) -> None:
    a, b, absent = _write(tmp_path, "a"), _write(tmp_path, "b"), tmp_path / "c"
    groups = {"estado": [absent], "publicacao": [a], "remontagem": [a, b]}
    assert bundle_files(tmp_path, groups, ["remontagem"]) == {"remontagem": ("b",)}


def test_file_outside_the_project_is_an_error(tmp_path: Path) -> None:
    outside = _write(tmp_path, "fora.parquet")
    with pytest.raises(ValueError, match="fora"):
        bundle_files(tmp_path / "projeto", {"estado": [outside]})


def test_product_bundle_has_the_three_groups_and_the_state() -> None:
    groups = product_bundle(_state())
    assert tuple(groups) == GROUPS
    assert PRODUCT_STATE in groups["estado"]


def test_raw_aneel_files_never_enter() -> None:
    files = {p for paths in product_bundle(_state()).values() for p in paths}
    assert not files & {PROJECT_ROOT / s.raw_path for s in _state().values()}
    assert {PROJECT_ROOT / s.extract_path for s in _state().values()} <= files


def test_showcase_of_the_old_site_never_enters() -> None:
    # Os produtos do site moram no banco da API (D-039). Sem as fotos, a lista antiga só
    # encheria o registro da nuvem de avisos falsos.
    assert VITRINE_FILE not in {p for paths in product_bundle(_state()).values() for p in paths}


def test_directories_become_their_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fits, sp = tmp_path / "modelos", tmp_path / "sp"
    fit = _write(fits, "ce/semana/ajuste.txt")
    panel = _write(sp, "atual/painel_edp_sp.parquet")
    model = _write(sp, "atual/trechos_modelo_edp_sp.parquet")
    monkeypatch.setattr(bundle, "PRODUCT_FITS_DIR", fits)
    monkeypatch.setattr(bundle, "PRODUCT_SP_DIR", sp)
    groups = product_bundle(_state())
    assert {fit, panel} <= set(groups["publicacao"])
    # Só a remontagem escreve os trechos do modelo, e ninguém os lê depois dela.
    assert model not in {p for paths in groups.values() for p in paths}
    assert PRODUCT_FITS_DIR not in groups["publicacao"]
