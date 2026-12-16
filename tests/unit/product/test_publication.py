"""Arquivo de publicação da API (D-038): formato e troca atômica.

Desde a D-039 a vitrine não vai neste arquivo: os produtos ficam no banco da API.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from risco_energia_ce.errors import PublicationError
from risco_energia_ce.product.publication import publication_payload, write_publication

WHEN = datetime(2026, 12, 5, 13, 12, 33, tzinfo=UTC)
CE = {"sigla": "CE", "nome": "Ceará"}
DATA = {"uf": CE, "previsao": {"hoje": "2026-12-05"}, "municipios": [{"codigo": "2304400"}]}


def test_payload_format() -> None:
    payload = publication_payload({**DATA, "vitrine": {"v1": True}}, WHEN)

    # Só os números: a vitrine da página v1 fica fora (princípio 9, D-039).
    assert payload == {
        "versao_esquema": 2,
        "gerado_em": "2026-12-05T13:12:33+00:00",
        "dados": DATA,
    }


def test_payload_requires_a_timezone() -> None:
    with pytest.raises(ValueError, match="fuso"):
        publication_payload(DATA, datetime(2026, 12, 5, 13, 0))


def test_write_creates_the_folder_and_only_the_file(tmp_path: Path) -> None:
    out = tmp_path / "publicacao"

    path = write_publication(DATA, out, WHEN)

    assert path == out / "ce.json"
    assert json.loads(path.read_text(encoding="utf-8")) == publication_payload(DATA, WHEN)
    assert [p.name for p in out.iterdir()] == ["ce.json"]  # sem fotos/ e sem .tmp


def test_replace_is_retried_while_the_file_is_locked(tmp_path: Path) -> None:
    calls: list[float] = []
    failures = iter([PermissionError("em uso"), PermissionError("em uso")])

    def flaky_replace(src: Path, dst: Path) -> None:
        error = next(failures, None)
        if error:
            raise error
        src.replace(dst)

    path = write_publication(DATA, tmp_path, WHEN, replace=flaky_replace, sleep=calls.append)

    assert path.exists()
    assert calls == [0.2, 0.2]


def test_exhausted_retries_keep_the_previous_file(tmp_path: Path) -> None:
    write_publication({"uf": CE, "antes": True}, tmp_path, WHEN)

    def locked(src: Path, dst: Path) -> None:
        raise PermissionError("em uso")

    with pytest.raises(PublicationError, match="5 tentativas"):
        write_publication(DATA, tmp_path, WHEN, replace=locked, sleep=lambda s: None)

    kept = json.loads((tmp_path / "ce.json").read_text(encoding="utf-8"))
    assert kept["dados"] == {"uf": CE, "antes": True}
    assert not list(tmp_path.glob("*.tmp"))


def test_file_name_comes_from_the_state(tmp_path: Path) -> None:
    data = {"uf": {"sigla": "SP", "nome": "São Paulo"}, "municipios": []}
    path = write_publication(data, tmp_path, datetime(2026, 12, 16, tzinfo=UTC))
    assert path.name == "sp.json"
    assert json.loads(path.read_text(encoding="utf-8"))["versao_esquema"] == 2


def test_data_without_state_is_refused(tmp_path: Path) -> None:
    with pytest.raises(PublicationError, match="uf"):
        write_publication({"municipios": []}, tmp_path, datetime(2026, 12, 16, tzinfo=UTC))
