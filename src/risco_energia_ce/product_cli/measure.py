"""Tempo, pico do conjunto de trabalho e pico da memória reservada do processo (D-054 §5.8:
meta de 30 min e 8 GB para SP).

A memória reservada (commit) é a que o Windows cobre com RAM mais o arquivo de paginação:
quando ela passa do limite, o arquivo de paginação cresce no C:.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psutil


def peak_memory_bytes() -> int:
    """Pico de memória do processo; no Windows, `peak_wset`; fora dele, o RSS atual."""
    info = psutil.Process().memory_info()
    return int(getattr(info, "peak_wset", info.rss))


def peak_commit_bytes() -> int | None:
    """Pico da memória reservada do processo (`peak_pagefile`); só existe no Windows."""
    value = getattr(psutil.Process().memory_info(), "peak_pagefile", None)
    return None if value is None else int(value)


@contextmanager
def measured(record: dict[str, Any], step: str) -> Iterator[None]:
    """Grava em `record[step]` os segundos do bloco e os picos de memória ao fim dele."""
    start = time.perf_counter()
    try:
        yield
    finally:
        record[step] = {
            "segundos": round(time.perf_counter() - start, 1),
            "pico_memoria_bytes": peak_memory_bytes(),
            "pico_memoria_reservada_bytes": peak_commit_bytes(),
        }
