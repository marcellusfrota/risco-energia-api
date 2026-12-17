"""As rotas antigas respondem como antes do esquema 2 (D-054): mesmas respostas com os mesmos
dados. `legacy_responses.json` foi gravado com o código anterior e o arquivo sintético dos
testes; a ficha do município só ganha campos novos."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

LEGACY: dict[str, Any] = json.loads(
    Path(__file__).with_name("legacy_responses.json").read_text(encoding="utf-8")
)
NEW_IN_DETAIL = {"state", "distributors"}


@pytest.mark.parametrize("path", sorted(LEGACY))
def test_old_routes_answer_as_before(client: TestClient, path: str) -> None:
    response = client.get(path)
    body = response.json()
    if path.startswith("/v1/municipalities/"):
        body = {k: v for k, v in body.items() if k not in NEW_IN_DETAIL}
    assert (response.status_code, body) == (200, LEGACY[path])
