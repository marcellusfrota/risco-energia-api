"""A chave do ajuste segue o conteúdo dos painéis, os parâmetros e o código do modelo."""

import ast
import importlib.metadata
import importlib.util
import os
from datetime import date
from pathlib import Path

import pytest

from risco_energia_ce.product import fit_key as fit_key_module
from risco_energia_ce.product.fit_key import FIT_MODULES, code_version, fit_key

START_MODULES = (
    "risco_energia_ce.product.forecast",
    "risco_energia_ce.product.region_forecast",
    "risco_energia_ce.product.fit_store",
)


def _panel(tmp_path: Path, content: bytes, name: str = "painel.parquet") -> Path:
    path = tmp_path / name
    path.write_bytes(content)
    return path


def test_key_follows_file_content_not_mtime(tmp_path: Path) -> None:
    f = _panel(tmp_path, b"abc")
    k1 = fit_key("ce", "semana", {"painel": f}, {})
    os.utime(f, (0, 0))
    assert fit_key("ce", "semana", {"painel": f}, {}) == k1
    f.write_bytes(b"abd")
    assert fit_key("ce", "semana", {"painel": f}, {}) != k1


def test_key_changes_with_scope_horizon_and_each_param(tmp_path: Path) -> None:
    files = {"painel": _panel(tmp_path, b"abc")}
    keys = {
        fit_key("ce", "semana", files, {}),
        fit_key("sp", "semana", files, {}),
        fit_key("ce", "mes", files, {}),
        fit_key("ce", "semana", files, {"dados_ate": date(2026, 10, 31)}),
        fit_key("ce", "semana", files, {"dados_ate": date(2026, 11, 30)}),
        fit_key("ce", "semana", files, {"meses_sem_dado": {"x": []}}),
        fit_key("ce", "semana", files, {"meses_sem_dado": {"x": [date(2026, 9, 1)]}}),
    }
    assert len(keys) == 7


def test_key_ignores_the_order_of_params_and_files(tmp_path: Path) -> None:
    a, b = _panel(tmp_path, b"a", "a.parquet"), _panel(tmp_path, b"b", "b.parquet")
    one = fit_key("sp", "mes", {"x": a, "y": b}, {"rotulo": "y_k100", "modelo": "J1D"})
    two = fit_key("sp", "mes", {"y": b, "x": a}, {"modelo": "J1D", "rotulo": "y_k100"})
    assert one == two


PROJECT = "risco_energia_ce"


def _is_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:  # `name` é um valor de um módulo, não um submódulo
        return False


def _imported_project_modules(name: str) -> set[str]:
    """Módulos do projeto que o código-fonte de `name` importa, lidos pela árvore sintática.

    Pega também os valores importados pelo nome (`from x import CONSTANTE`), que não aparecem
    como módulo em `vars()` depois do import.
    """
    spec = importlib.util.find_spec(name)
    assert spec is not None and spec.origin is not None
    tree = ast.parse(Path(spec.origin).read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names if a.name.split(".")[0] == PROJECT}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            if node.module.split(".")[0] != PROJECT:
                continue
            for alias in node.names:
                child = f"{node.module}.{alias.name}"
                names.add(child if _is_module(child) else node.module)
    return names


def test_the_scan_sees_constants_imported_by_name() -> None:
    # modeling/panel.py só importa CLASS_UNPLANNED de normalization.trechos
    assert "risco_energia_ce.normalization.trechos" in _imported_project_modules(
        "risco_energia_ce.modeling.panel"
    )


def test_fit_modules_cover_the_fit_code() -> None:
    seen: set[str] = set()
    todo = list(START_MODULES)
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(_imported_project_modules(name) - seen)
    assert seen - {"risco_energia_ce.errors"} <= set(FIT_MODULES)
    for name in FIT_MODULES:
        spec = importlib.util.find_spec(name)
        assert spec is not None and spec.origin is not None
        assert "risco_energia_ce.config" not in Path(spec.origin).read_text(encoding="utf-8")


@pytest.mark.parametrize("library", ["pyarrow", "scikit-learn"])
def test_code_version_follows_pyarrow_and_scikit_learn(
    monkeypatch: pytest.MonkeyPatch, library: str
) -> None:
    real = importlib.metadata.version
    before = code_version()
    monkeypatch.setattr(
        importlib.metadata, "version", lambda name: "0.0.0" if name == library else real(name)
    )
    assert code_version() != before


def test_code_version_ignores_the_line_endings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """O Git grava CRLF no Windows e LF no Linux: o mesmo código tem de dar a mesma chave, ou a
    rotina na nuvem treinaria sempre."""
    module = tmp_path / "modulo_do_ajuste.py"
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(fit_key_module, "FIT_MODULES", ("modulo_do_ajuste",))

    def version(source: bytes) -> str:
        module.write_bytes(source)
        return fit_key_module.code_version()

    assert version(b"A = 1\r\nB = 2\r\n") == version(b"A = 1\nB = 2\n")
    assert version(b"A = 1\nB = 2\n") != version(b"A = 1\nB = 3\n")
