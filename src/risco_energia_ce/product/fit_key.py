"""Chave do ajuste guardado do modelo de chance (D-054 §5.8: a versão dos dados como chave).

A chave junta o sha256 dos painéis, os parâmetros do ajuste, o código-fonte dos módulos de que
o ajuste depende e as versões das bibliotecas que fazem as contas. O código entra na chave
para que uma mudança nele (em `LGBM_PARAMS`, por exemplo) nunca reaproveite, por descuido, um
ajuste antigo: basta editar um desses módulos para o próximo dia treinar de novo. Um teste
lê os imports pela árvore sintática (inclusive as constantes importadas pelo nome) e confere
que todo módulo do projeto alcançado pelo ajuste está em `FIT_MODULES`.
"""

import hashlib
import importlib.metadata
import importlib.util
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from risco_energia_ce.ingestion.download import sha256_file

FIT_MODULES: tuple[str, ...] = (
    "risco_energia_ce.modeling.baselines",
    "risco_energia_ce.modeling.horizons",
    "risco_energia_ce.modeling.metrics",
    "risco_energia_ce.modeling.ml_models",
    "risco_energia_ce.modeling.panel",
    "risco_energia_ce.modeling.protocol",
    "risco_energia_ce.modeling.region_windows",
    "risco_energia_ce.normalization.schema_map",
    "risco_energia_ce.normalization.trechos",
    "risco_energia_ce.product.fit_store",
    "risco_energia_ce.product.forecast",
    "risco_energia_ce.product.live_fit",
    "risco_energia_ce.product.region_forecast",
    "risco_energia_ce.profiling.columns",
    "risco_energia_ce.sources.models",
)
LIBRARIES: tuple[str, ...] = ("lightgbm", "numpy", "pandas", "pyarrow", "scikit-learn")


def code_version() -> str:
    """sha256 do código-fonte de `FIT_MODULES` e das versões de `LIBRARIES`."""
    digest = hashlib.sha256()
    for name in sorted(FIT_MODULES):
        spec = importlib.util.find_spec(name)
        if spec is None or spec.origin is None:
            raise ModuleNotFoundError(f"Módulo do ajuste não encontrado: {name}")
        digest.update(name.encode("utf-8"))
        # O Git grava CRLF no Windows e LF no Linux; a quebra de linha não muda o modelo.
        digest.update(Path(spec.origin).read_bytes().replace(b"\r\n", b"\n"))
    for library in LIBRARIES:
        digest.update(f"{library}=={importlib.metadata.version(library)}".encode())
    return digest.hexdigest()


def fit_key(scope: str, horizon: str, files: Mapping[str, Path], params: Mapping[str, Any]) -> str:
    """Chave de um ajuste: `scope` (estado), horizonte, conteúdo de `files` e `params`.

    Só o conteúdo dos arquivos conta, não a data deles. As datas de `params` entram em ISO.
    """
    payload = {
        "escopo": scope,
        "horizonte": horizon,
        "arquivos": {name: sha256_file(path) for name, path in files.items()},
        "parametros": dict(params),
        "codigo": code_version(),
    }
    text = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
