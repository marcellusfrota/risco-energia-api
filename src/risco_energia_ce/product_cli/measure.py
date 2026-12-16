"""Tempo e pico de memória do processo (D-054 §5.8: meta de 30 min e 8 GB para SP)."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psutil


def peak_memory_bytes() -> int:
    """Pico de memória do processo; no Windows, `peak_wset`; fora dele, o RSS atual."""
    info = psutil.Process().memory_info()
    return int(getattr(info, "peak_wset", info.rss))


@contextmanager
def measured(record: dict[str, Any], step: str) -> Iterator[None]:
    """Grava em `record[step]` os segundos do bloco e o pico de memória ao fim dele."""
    start = time.perf_counter()
    try:
        yield
    finally:
        record[step] = {
            "segundos": round(time.perf_counter() - start, 1),
            "pico_memoria_bytes": peak_memory_bytes(),
        }
