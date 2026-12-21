"""Arquivo de publicação da API do Luzômetro (D-038): o contrato entre o pipeline e a API.

Formato: desenho `2026-12-05-v2-api-front-design.md` §4 (fora do repositório). Um arquivo
por estado (`ce.json`, `sp.json`), esquema 3: o 2 (D-054 §5.6) mais a página de cada
distribuidora (D-056). A API lê o arquivo a cada pedido; por isso a troca é atômica
(`os.replace`).

Desde a D-039 o arquivo leva só os números: os produtos da vitrine moram no banco da API
(dados de risco e dados comerciais separados, SPECS §2, princípio 9). O site v1 continua
lendo a vitrine de `data/vitrine/`.
"""

import json
import logging
import os
import time
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from risco_energia_ce.errors import PublicationError

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 3
# No Windows, `os.replace` falha se a API estiver com o arquivo aberto naquele instante.
REPLACE_ATTEMPTS = 5
REPLACE_WAIT_S = 0.2

Replace = Callable[[Path, Path], None]
Sleep = Callable[[float], None]


def publication_file(data: Mapping[str, Any]) -> str:
    """`ce.json`, `sp.json`: o nome sai da sigla do estado nos dados."""
    try:
        return f"{str(data['uf']['sigla']).lower()}.json"
    except (KeyError, TypeError) as exc:
        raise PublicationError("Dados sem `uf.sigla`: não dá para escolher o arquivo.") from exc


def publication_payload(data: Mapping[str, Any], generated_at: datetime) -> dict[str, Any]:
    """Conteúdo do arquivo. `data` é o que a página v1 recebe, sem a vitrine dela."""
    if generated_at.tzinfo is None:
        raise ValueError("gerado_em precisa ter fuso horário")
    return {
        "versao_esquema": SCHEMA_VERSION,
        "gerado_em": generated_at.isoformat(timespec="seconds"),
        "dados": {k: v for k, v in data.items() if k != "vitrine"},
    }


def _swap(
    tmp: Path, final: Path, attempts: int, wait_s: float, replace: Replace, sleep: Sleep
) -> None:
    for attempt in range(1, attempts + 1):
        try:
            replace(tmp, final)
            return
        except PermissionError as exc:
            logger.warning("publication.replace_retry attempt=%d error=%s", attempt, exc)
            if attempt < attempts:
                sleep(wait_s)
    raise PublicationError(
        f"Não foi possível trocar {final.name} depois de {attempts} tentativas "
        "(o arquivo continua em uso)."
    )


def write_publication(
    data: Mapping[str, Any],
    out_dir: Path,
    generated_at: datetime,
    *,
    attempts: int = REPLACE_ATTEMPTS,
    wait_s: float = REPLACE_WAIT_S,
    replace: Replace = os.replace,
    sleep: Sleep = time.sleep,
) -> Path:
    """Grava `out_dir/<uf>.json`. Em caso de falha, o arquivo anterior fica no lugar."""
    payload = publication_payload(data, generated_at)
    final = out_dir / publication_file(data)
    tmp = final.with_name(final.name + ".tmp")
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        tmp.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
            newline="\n",
        )
        _swap(tmp, final, attempts, wait_s, replace, sleep)
    except OSError as exc:
        raise PublicationError(f"Falha ao gravar a publicação em {out_dir}: {exc}") from exc
    finally:
        tmp.unlink(missing_ok=True)
    logger.info("publication.written path=%s bytes=%d", final, final.stat().st_size)
    return final
