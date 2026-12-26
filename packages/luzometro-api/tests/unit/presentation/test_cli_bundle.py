"""`luzometro-admin bundle pull` e `push`, com armazenamento em memória."""

import json
from pathlib import Path

from typer.testing import CliRunner

from luzometro_api.presentation.cli.app import build_cli
from luzometro_api.presentation.cli.services import AdminServices, PublishingServices
from luzometro_fakes import (
    FakeForecastRecords,
    FakePhotos,
    FakePublicationSource,
    InMemoryBundleStore,
    InMemoryObjectStore,
    products_with,
)


def _run(store: InMemoryBundleStore, *args: str) -> tuple[int, str]:
    services = AdminServices(
        products_with(),
        FakePhotos({}),
        upgrade_database=lambda: "0001",
        publishing=PublishingServices(
            open_store=InMemoryObjectStore,
            publication=FakePublicationSource({}),
            records=FakeForecastRecords(),
            export_database=lambda: b"banco",
        ),
        open_bundle=lambda: store,
    )
    result = CliRunner().invoke(build_cli(services), ["bundle", *args])
    return result.exit_code, result.output


def _list(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "lista.json"
    path.write_text(content, encoding="utf-8")
    return path


def test_push_and_pull_report_what_moved(tmp_path: Path) -> None:
    store, source, target = InMemoryBundleStore(), tmp_path / "a", tmp_path / "b"
    (source / "data").mkdir(parents=True)
    (source / "data" / "e.json").write_bytes(b"x" * 2048)
    listed = _list(tmp_path, json.dumps({"grupos": {"estado": ["data/e.json"]}}))

    code, out = _run(store, "push", "--raiz", str(source), "--lista", str(listed))
    assert (code, out.strip()) == (0, "Enviados 1 arquivo(s), 2 KB; 0 já estavam iguais.")

    code, out = _run(store, "pull", "--raiz", str(target), "--grupo", "estado")
    assert (code, out.strip()) == (0, "Baixados 1 arquivo(s), 2 KB; 0 já estavam iguais.")
    assert (target / "data" / "e.json").stat().st_size == 2048


def test_pull_without_a_bundle_exits_with_one(tmp_path: Path) -> None:
    code, out = _run(InMemoryBundleStore(), "pull", "--raiz", str(tmp_path), "--grupo", "estado")
    assert code == 1 and "ainda não foi enviado" in out


def test_push_refuses_a_broken_list(tmp_path: Path) -> None:
    for content in ("nada", "[]", '{"grupos": {"estado": "x"}}', '{"grupos": {}}'):
        store = InMemoryBundleStore()
        listed = _list(tmp_path, content)
        code, out = _run(store, "push", "--raiz", str(tmp_path), "--lista", str(listed))
        assert code == 1 and "lista" in out, content
        assert store.calls == []
