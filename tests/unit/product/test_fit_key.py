"""A chave do ajuste segue o conteúdo dos painéis, os parâmetros e o código do modelo."""

import importlib
import importlib.util
import os
import types
from datetime import date
from pathlib import Path

from risco_energia_ce.product.fit_key import FIT_MODULES, fit_key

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


def _project_modules(module: types.ModuleType) -> set[str]:
    names = set()
    for value in vars(module).values():
        name = value.__name__ if isinstance(value, types.ModuleType) else None
        name = name or getattr(value, "__module__", None)
        if isinstance(name, str) and name.startswith("risco_energia_ce."):
            names.add(name)
    return names


def test_fit_modules_cover_the_fit_code() -> None:
    seen: set[str] = set()
    todo = list(START_MODULES)
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(_project_modules(importlib.import_module(name)) - seen)
    assert seen - {"risco_energia_ce.errors"} <= set(FIT_MODULES)
    for name in FIT_MODULES:
        spec = importlib.util.find_spec(name)
        assert spec is not None and spec.origin is not None
        assert "risco_energia_ce.config" not in Path(spec.origin).read_text(encoding="utf-8")
