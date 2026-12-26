"""Leitura das chances por circuito que o pipeline grava ao lado da publicação."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from luzometro_api.domain.errors import ForecastRecordUnavailableError
from luzometro_api.infrastructure.publication.local_records import LocalForecastRecords


def _write(root: Path, text: str) -> None:
    folder = root / "previsoes"
    folder.mkdir()
    (folder / "ce.json").write_text(text, encoding="utf-8")


def test_reads_the_moment_and_the_raw_content(tmp_path: Path) -> None:
    text = '{"gerado_em": "2026-12-29T09:25:12+00:00", "circuitos": []}'
    _write(tmp_path, text)
    record = LocalForecastRecords(tmp_path).load("ce")
    assert record.generated_at == datetime(2026, 12, 29, 9, 25, 12, tzinfo=UTC)
    assert record.content == text.encode()


@pytest.mark.parametrize("text", [None, "{", "[]", "{}", '{"gerado_em": "ontem"}'])
def test_missing_or_broken_record(tmp_path: Path, text: str | None) -> None:
    if text is not None:
        _write(tmp_path, text)
    with pytest.raises(ForecastRecordUnavailableError, match="ce"):
        LocalForecastRecords(tmp_path).load("ce")
