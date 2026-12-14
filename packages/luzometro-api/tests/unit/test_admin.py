"""Raiz de composição da linha de comando (`luzometro-admin`) com um SQLite temporário."""

from pathlib import Path

from typer.testing import CliRunner

from luzometro_api.admin import build_admin
from luzometro_api.infrastructure.settings import Settings
from luzometro_db import sqlite_url
from luzometro_fakes import WEBP

runner = CliRunner()


def test_admin_end_to_end(tmp_path: Path) -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url=sqlite_url(tmp_path / "banco" / "admin.db"),
        media_dir=tmp_path / "midia",
    )
    cli = build_admin(settings)
    photo = tmp_path / "foto.webp"
    photo.write_bytes(WEBP)

    upgrade = runner.invoke(cli, ["db", "upgrade"])
    assert upgrade.exit_code == 0 and "revisão 0002" in upgrade.output
    add = runner.invoke(
        cli,
        ["products", "add", "--title", "Nobreak", "--store", "Loja",
         "--url", "https://loja.example/a", "--photo", str(photo),
         "--category", "climatizacao"],
    )  # fmt: skip
    assert add.exit_code == 0, add.output
    listed = runner.invoke(cli, ["products", "list"])
    assert "Nobreak" in listed.output and "visível" in listed.output
    assert [p.suffix for p in (tmp_path / "midia").iterdir()] == [".webp"]


def test_admin_without_schema_explains_what_to_do(tmp_path: Path) -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url=sqlite_url(tmp_path / "novo.db"),
        media_dir=tmp_path / "midia",
    )
    result = runner.invoke(build_admin(settings), ["products", "list"])
    assert result.exit_code == 1
    assert "db upgrade" in result.output


def test_publication_without_bucket_says_what_to_configure(tmp_path: Path) -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url=sqlite_url(tmp_path / "novo.db"),
        media_dir=tmp_path / "midia",
        publication_dir=tmp_path / "publicacao",
        data_bucket=None,
    )
    result = runner.invoke(build_admin(settings), ["publication", "push"])
    assert result.exit_code == 1
    assert "LUZOMETRO_DATA_BUCKET" in result.output
