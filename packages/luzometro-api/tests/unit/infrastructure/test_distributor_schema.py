"""Esquema 3 da publicação: a página de cada distribuidora (D-056)."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from luzometro_api.infrastructure.publication.schema import PublicationFile
from luzometro_pages import with_pages

PAGE: tuple[str | int, ...] = ("dados", "distribuidoras", 0, "pagina")


def _at(doc: Any, path: tuple[str | int, ...]) -> Any:
    for key in path:
        doc = doc[key]
    return doc


def test_schema_3_file_is_valid(payload: dict[str, Any]) -> None:
    file = PublicationFile.model_validate(with_pages(payload))
    page = file.dados.distribuidoras[0].pagina
    assert file.versao_esquema == 3 and page is not None
    assert page.serie.recente is not None and page.serie.recente.meses_fora == [9]
    assert page.carater.hora_inicio is not None and len(page.carater.hora_inicio) == 24


def test_schema_2_file_still_validates_without_pages(payload: dict[str, Any]) -> None:
    file = PublicationFile.model_validate(payload)
    assert file.versao_esquema == 2 and file.dados.distribuidoras[0].pagina is None


def test_hidden_city_line_has_only_code_and_division(payload: dict[str, Any]) -> None:
    doc = with_pages(payload)
    cities = _at(doc, PAGE)["cidades"]
    code = cities["linhas"][0]["codigo"]
    cities["linhas"][0] = {"codigo": code, "dividida": True, "oculto": True}
    page = PublicationFile.model_validate(doc).dados.distribuidoras[0].pagina
    assert page is not None
    line = page.cidades.linhas[0]
    assert line.oculto and line.horas is None and line.razao is None and line.faixa is None


BREAKS: list[Callable[[dict[str, Any]], object]] = [
    lambda d: d.update(versao_esquema=4),
    lambda d: _at(d, PAGE)["carater"].update(hora_inicio=[0.5, 0.5]),
    lambda d: _at(d, PAGE)["cidades"]["linhas"][0].update(faixa="longe"),
    lambda d: _at(d, PAGE)["dados"].update(ultimo_mes_publicado="setembro"),
    lambda d: _at(d, PAGE)["serie"]["recente"].update(meses_fora=[13]),
    lambda d: _at(d, PAGE).pop("modelo"),
]


@pytest.mark.parametrize("breaks", BREAKS)
def test_broken_page_is_rejected(
    payload: dict[str, Any], breaks: Callable[[dict[str, Any]], object]
) -> None:
    doc = with_pages(payload)
    breaks(doc)
    with pytest.raises(ValidationError):
        PublicationFile.model_validate(doc)
