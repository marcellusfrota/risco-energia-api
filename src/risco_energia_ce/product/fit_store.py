"""Ajuste do modelo de chance guardado em disco (D-054 §5.8).

Só a versão atual, uma pasta por estado e horizonte. O LightGBM vai no formato de texto do
próprio LightGBM; o resto do ajuste, em JSON. Nada de pickle. Um cache ausente, corrompido,
de outra chave ou que não serve para as entradas vira treino novo, com aviso: o cache nunca
para a publicação.
"""

import hashlib
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import lightgbm as lgb
import pandas as pd
from lightgbm.basic import LightGBMError

from risco_energia_ce.product.live_fit import FitMismatchError, LiveFit

logger = logging.getLogger(__name__)

FIT_FILE = "ajuste.json"
BOOSTER_FILE = "lightgbm.txt"
_READ_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, LightGBMError)
CONTENT_SHA = "conteudo_sha256"


def _replace(path: Path, data: bytes) -> None:
    """Grava ao lado e troca: quem lê nunca vê um arquivo pela metade no lugar do antigo."""
    tmp = path.with_name(path.name + ".novo")
    tmp.write_bytes(data)
    tmp.replace(path)


def _content_sha(payload: dict[str, Any]) -> str:
    """sha256 dos campos do ajuste (menos o próprio sha), em forma canônica."""
    fields = {k: v for k, v in payload.items() if k != CONTENT_SHA}
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode("utf-8")).hexdigest()


def save_fit(directory: Path, key: str, fit: LiveFit) -> int:
    """Grava o ajuste em `directory`, no lugar do anterior; devolve os bytes gravados.

    O LightGBM vai primeiro e o JSON por último, com o sha256 do modelo: um modelo que não
    confere com o JSON (gravação interrompida) é lido como corrompido. O JSON leva também
    o sha256 dos próprios campos, para um número alterado depois da gravação não passar.
    Em bytes, para o Windows não trocar as quebras de linha do texto do LightGBM.
    """
    directory.mkdir(parents=True, exist_ok=True)
    booster_path = directory / BOOSTER_FILE
    booster_sha: str | None = None
    written = 0
    if fit.booster is not None:
        text = fit.booster.model_to_string().encode("utf-8")
        _replace(booster_path, text)
        booster_sha = hashlib.sha256(text).hexdigest()
        written += len(text)
    else:
        booster_path.unlink(missing_ok=True)
    payload: dict[str, Any] = {
        "chave": key,
        "modelo": fit.model,
        "p0": float(fit.p0),
        "fatores": {str(m): float(f) for m, f in sorted(fit.factors.items())},
        "limites": [float(e) for e in fit.edges],
        "probabilidades": [float(p) for p in fit.prob],
        "variaveis": list(fit.features),
        "distribuidoras": list(fit.levels),
        "lightgbm_sha256": booster_sha,
    }
    payload[CONTENT_SHA] = _content_sha(payload)
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    _replace(directory / FIT_FILE, data)
    return written + len(data)


def _from_payload(directory: Path, data: dict[str, Any]) -> LiveFit:
    booster = None
    sha = data["lightgbm_sha256"]
    if sha is not None:
        raw = (directory / BOOSTER_FILE).read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"{BOOSTER_FILE} não confere com o sha256 do ajuste.")
        booster = lgb.Booster(model_str=raw.decode("utf-8"))
    return LiveFit(
        model=str(data["modelo"]),
        p0=float(data["p0"]),
        factors={int(m): float(f) for m, f in data["fatores"].items()},
        edges=tuple(float(e) for e in data["limites"]),
        prob=tuple(float(p) for p in data["probabilidades"]),
        booster=booster,
        features=tuple(str(c) for c in data["variaveis"]),
        levels=tuple(str(s) for s in data["distribuidoras"]),
    )


def load_fit(directory: Path, key: str) -> LiveFit | None:
    """O ajuste guardado com a chave `key`; `None` se não há, se é de outra chave ou se não
    pôde ser lido."""
    path = directory / FIT_FILE
    if not path.exists():
        logger.warning("fit_cache.miss dir=%s reason=ausente", directory)
        return None
    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
        if data["chave"] != key:
            logger.info("fit_cache.miss dir=%s reason=chave_diferente", directory)
            return None
        if data[CONTENT_SHA] != _content_sha(data):
            raise ValueError(f"{FIT_FILE} não confere com o sha256 dos próprios campos.")
        return _from_payload(directory, data)
    except _READ_ERRORS as exc:
        logger.warning("fit_cache.miss dir=%s reason=corrompido error=%s", directory, exc)
        return None


def cached_forecast(
    directory: Path | None,
    key: str,
    train: Callable[[], LiveFit],
    predict: Callable[[LiveFit], pd.DataFrame],
) -> pd.DataFrame:
    """A previsão com o ajuste guardado em `directory` sob `key`, ou com um ajuste novo.

    Sem `directory`, treina sempre (a pesquisa). Um ajuste novo é gravado; se a gravação
    falhar (disco cheio, por exemplo), fica o aviso e a previsão segue.
    """
    if directory is None:
        return predict(train())
    fit = load_fit(directory, key)
    if fit is not None:
        try:
            result = predict(fit)
        except FitMismatchError as exc:
            logger.warning(
                "fit_cache.miss dir=%s reason=variaveis_diferentes error=%s", directory, exc
            )
        else:
            logger.info("fit_cache.hit dir=%s", directory)
            return result
    fit = train()
    try:
        size = save_fit(directory, key, fit)
    except OSError as exc:
        logger.warning("fit_cache.save_failed dir=%s error=%s", directory, exc)
    else:
        logger.info("fit_cache.saved dir=%s bytes=%d", directory, size)
    return predict(fit)
