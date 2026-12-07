"""Regra de dependência da Clean Architecture, verificada nos imports de cada arquivo."""

import ast
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[2] / "src" / "luzometro_api"
# Camadas que cada camada pode importar (as setas apontam para dentro).
ALLOWED = {
    "domain": {"domain"},
    "application": {"domain", "application"},
    "infrastructure": {"domain", "application", "infrastructure"},
    "presentation": {"domain", "application", "presentation"},
}
MAX_LINES = 150  # diretriz do usuário: arquivos pequenos
PIPELINE = Path(__file__).resolve().parents[4] / "src" / "risco_energia_ce"
CLOUD = {"boto3", "botocore", "mangum"}
CLOUD_ALLOWED = ("infrastructure/storage/", "lambda_main.py")


def _files(layer: str | None = None) -> list[Path]:
    root = PACKAGE / layer if layer else PACKAGE
    return sorted(root.rglob("*.py"))


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path.name}: use imports absolutos"
            found.add(node.module or "")
    return found


def _layer(module: str) -> str | None:
    parts = module.split(".")
    return parts[1] if parts[0] == "luzometro_api" and len(parts) > 1 else None


@pytest.mark.parametrize("layer", sorted(ALLOWED))
def test_layers_only_import_inward(layer: str) -> None:
    for path in _files(layer):
        for module in _imports(path):
            target = _layer(module)
            assert target is None or target in ALLOWED[layer], f"{path.name} importa {module}"


@pytest.mark.parametrize("layer", ["domain", "application"])
def test_inner_layers_use_only_the_standard_library(layer: str) -> None:
    for path in _files(layer):
        for module in _imports(path):
            top = module.split(".")[0]
            assert top in sys.stdlib_module_names or top == "luzometro_api", (
                f"{path.name} importa {module}"
            )


def test_nothing_imports_the_research_pipeline() -> None:
    for path in _files():
        assert not any(m.split(".")[0] == "risco_energia_ce" for m in _imports(path)), path.name


def test_files_stay_small() -> None:
    for path in _files():
        lines = len(path.read_text(encoding="utf-8").splitlines())
        assert lines <= MAX_LINES, f"{path.relative_to(PACKAGE)} tem {lines} linhas"


def _top_level_imports(path: Path) -> set[str]:
    """Pacotes de primeiro nível importados; aceita imports relativos, como os do pipeline."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found


def test_cloud_sdks_stay_at_the_edges() -> None:
    """O SDK da AWS e o adaptador da Lambda só entram no armazenamento e na raiz da Lambda."""
    for path in _files():
        relative = path.relative_to(PACKAGE).as_posix()
        if not relative.startswith(CLOUD_ALLOWED):
            assert not _top_level_imports(path) & CLOUD, f"{relative} importa SDK de nuvem"


def test_research_pipeline_has_no_cloud_dependency() -> None:
    files = sorted(PIPELINE.rglob("*.py"))
    assert files, f"pipeline não encontrado em {PIPELINE}"
    for path in files:
        assert not _top_level_imports(path) & CLOUD, f"{path.name} importa SDK de nuvem"
