"""`luzometro-admin` com repositório e fotos em memória."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from luzometro_api.presentation.cli.app import build_cli
from luzometro_api.presentation.cli.services import AdminServices, PublishingServices
from luzometro_fakes import (
    PNG,
    WEBP,
    FakeForecastRecords,
    FakePhotos,
    FakePublicationSource,
    InMemoryBundleStore,
    InMemoryObjectStore,
    InMemoryProducts,
    OfflineProducts,
)

runner = CliRunner()
# Os comandos de cadastro não enviam nada: o bucket fica em memória.
PUBLISHING = PublishingServices(
    open_store=InMemoryObjectStore,
    publication=FakePublicationSource(),
    records=FakeForecastRecords(),
    export_database=lambda: b"",
)


@pytest.fixture
def services() -> AdminServices:
    return AdminServices(
        InMemoryProducts(),
        FakePhotos(),
        upgrade_database=lambda: "0001",
        publishing=PUBLISHING,
        open_bundle=InMemoryBundleStore,
    )


def _run(services: AdminServices, *args: str) -> tuple[int, str]:
    result = runner.invoke(build_cli(services), list(args))
    return result.exit_code, result.output


def _add(services: AdminServices, photo: Path, url: str = "https://meli.la/a") -> tuple[int, str]:
    return _run(
        services, "products", "add", "--title", "Nobreak", "--store", "Mercado Livre",
        "--url", url, "--photo", str(photo), "--category", "energia-de-reserva",
    )  # fmt: skip


def test_add_list_hide_show(services: AdminServices, tmp_path: Path) -> None:
    photo = tmp_path / "foto.webp"
    photo.write_bytes(WEBP)

    code, out = _add(services, photo)
    assert code == 0 and "Produto 1 cadastrado" in out
    assert "visível" in _run(services, "products", "list")[1]
    assert "oculto" in _run(services, "products", "hide", "1")[1]
    assert "visível" in _run(services, "products", "show", "1")[1]


def test_errors_are_friendly(services: AdminServices, tmp_path: Path) -> None:
    photo = tmp_path / "foto.webp"
    photo.write_bytes(WEBP)
    _add(services, photo)

    code, out = _add(services, photo)
    assert code == 1 and "Erro: O produto 1 já usa esse link." in out
    code, out = _add(services, tmp_path / "nao-existe.webp", "https://meli.la/b")
    assert code == 1 and "não consegui ler" in out
    code, out = _run(services, "products", "hide", "42")
    assert code == 1 and "Não existe produto com o número 42" in out


def test_edit_and_remove(services: AdminServices, tmp_path: Path) -> None:
    photo = tmp_path / "foto.webp"
    photo.write_bytes(WEBP)
    _add(services, photo)
    new_photo = tmp_path / "nova.png"
    new_photo.write_bytes(PNG)

    code, out = _run(
        services, "products", "edit", "1", "--title", "Outro", "--photo", str(new_photo)
    )
    assert code == 0 and "Outro" in out
    code, out = _run(services, "products", "remove", "1", "--yes")
    assert code == 0 and "apagado" in out
    assert "Nenhum produto" in _run(services, "products", "list")[1]


def test_import_vitrine(services: AdminServices, tmp_path: Path) -> None:
    (tmp_path / "a.webp").write_bytes(WEBP)
    vitrine = {
        "produtos": [
            {"titulo": "A", "fornecedor": "Loja", "link": "https://meli.la/a", "foto": "a.webp"},
            {"titulo": "A", "fornecedor": "Loja", "link": "https://meli.la/a", "foto": "a.webp"},
            {"titulo": "B", "fornecedor": "Loja", "link": "https://meli.la/b", "foto": "b.webp"},
        ],
        "formulario_anunciantes": "https://docs.google.com/forms/x",
    }
    path = tmp_path / "vitrine.json"
    path.write_text(json.dumps(vitrine), encoding="utf-8")

    code, out = _run(
        services, "products", "import-vitrine", str(path), "--category", "energia-solar"
    )

    assert code == 0
    assert "LUZOMETRO_ADVERTISER_FORM_URL=https://docs.google.com/forms/x" in out
    assert "pulado (link já cadastrado)" in out and "foto b.webp não encontrada" in out
    assert "3 lidos, 1 cadastrados, 2 não." in out


def test_db_upgrade(services: AdminServices) -> None:
    assert _run(services, "db", "upgrade") == (0, "Banco atualizado (revisão 0001).\n")


def test_unavailable_database_suggests_the_fix() -> None:
    services = AdminServices(
        OfflineProducts(),
        FakePhotos(),
        upgrade_database=lambda: "0001",
        publishing=PUBLISHING,
        open_bundle=InMemoryBundleStore,
    )
    code, out = _run(services, "products", "list")
    assert code == 1
    assert "LUZOMETRO_DATABASE_URL" in out and "db upgrade" in out
    assert "Traceback" not in out
