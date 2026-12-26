"""`luzometro-admin publication push` e `products publish`, com bucket em memória."""

from pathlib import Path

from typer.testing import CliRunner

from luzometro_api.application.history import ForecastRecord
from luzometro_api.application.publishing import (
    DATABASE_KEY,
    MEDIA_PREFIX,
    LocalPublication,
    publication_key,
)
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.presentation.cli.app import build_cli
from luzometro_api.presentation.cli.services import AdminServices, PublishingServices
from luzometro_fakes import (
    NOBREAK,
    WEBP,
    FakeForecastRecords,
    FakePhotos,
    FakePublicationSource,
    InMemoryBundleStore,
    InMemoryObjectStore,
    products_with,
)

runner = CliRunner()
REMINDER = "luzometro-admin products publish"


def _services(
    store: InMemoryObjectStore,
    publications: dict[str, LocalPublication] | None = None,
    records: dict[str, ForecastRecord] | None = None,
) -> AdminServices:
    return AdminServices(
        products_with(NOBREAK),
        FakePhotos({"nobreak.webp": WEBP}),
        upgrade_database=lambda: "0001",
        publishing=PublishingServices(
            open_store=lambda: store,
            publication=FakePublicationSource(publications),
            records=FakeForecastRecords(records),
            export_database=lambda: b"banco",
        ),
        open_bundle=InMemoryBundleStore,
    )


def _run(services: AdminServices, *args: str) -> tuple[int, str]:
    result = runner.invoke(build_cli(services), list(args))
    return result.exit_code, result.output


def test_publication_push_sends_each_state(snapshot: Snapshot, sp_snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    publications = {
        "ce": LocalPublication(b"{}", snapshot),
        "sp": LocalPublication(b"[]", sp_snapshot),
    }
    code, out = _run(_services(store, publications), "publication", "push")
    assert code == 0, out
    assert "CE: publicação enviada: versão v1, gerada em 2026-12-05 13:12 UTC, 2 bytes." in out
    assert "SP: publicação enviada: versão s1" in out
    assert set(store.objects) == {publication_key("ce"), publication_key("sp")}


def test_publication_push_with_one_state_missing(snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    services = _services(store, {"ce": LocalPublication(b"{}", snapshot)})
    code, out = _run(services, "publication", "push")
    assert code == 1
    assert "CE: publicação enviada" in out
    assert "SP: não enviada. Não achei o arquivo de publicação de sp." in out
    assert store.puts == [publication_key("ce")]


def _both(snapshot: Snapshot, sp_snapshot: Snapshot) -> dict[str, LocalPublication]:
    return {"ce": LocalPublication(b"{}", snapshot), "sp": LocalPublication(b"[]", sp_snapshot)}


def test_publication_push_with_history(snapshot: Snapshot, sp_snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    records = {
        "ce": ForecastRecord(snapshot.generated_at, b"1"),
        "sp": ForecastRecord(sp_snapshot.generated_at, b"2"),
    }
    services = _services(store, _both(snapshot, sp_snapshot), records)
    code, out = _run(services, "publication", "push", "--historico")
    assert code == 0, out
    assert "CE: histórico guardado em historico/ce/2026-12-05T131233Z/." in out
    kept = {key for key in store.objects if key.startswith("historico/")}
    assert {key.rsplit("/", 1)[1] for key in kept} == {"publicacao.json", "chances.json"}
    assert len(kept) == 4


def test_history_failure_keeps_the_publication_and_exits_with_1(
    snapshot: Snapshot, sp_snapshot: Snapshot
) -> None:
    store = InMemoryObjectStore()
    records = {"ce": ForecastRecord(snapshot.generated_at, b"1")}
    services = _services(store, _both(snapshot, sp_snapshot), records)
    code, out = _run(services, "publication", "push", "--historico")
    assert code == 1
    assert "SP: histórico incompleto. Não achei as chances de sp." in out
    assert {publication_key("ce"), publication_key("sp")} <= set(store.objects)


def test_history_skips_the_state_that_was_not_sent(snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    records = {"ce": ForecastRecord(snapshot.generated_at, b"1")}
    services = _services(store, {"ce": LocalPublication(b"{}", snapshot)}, records)
    code, out = _run(services, "publication", "push", "--historico")
    assert code == 1
    assert "SP: não enviada." in out and "SP: histórico" not in out


def test_publication_push_of_one_state(snapshot: Snapshot, sp_snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    services = _services(store, _both(snapshot, sp_snapshot))
    code, out = _run(services, "publication", "push", "--estado", "ce")
    assert code == 0, out
    assert store.puts == [publication_key("ce")]
    assert "SP" not in out


def test_publication_push_refuses_an_unknown_state() -> None:
    store = InMemoryObjectStore()
    code, _ = _run(_services(store), "publication", "push", "--estado", "rj")
    assert code != 0
    assert store.puts == []


def test_publication_pull_writes_what_is_on_air(tmp_path: Path) -> None:
    store = InMemoryObjectStore()
    for state in ("ce", "sp"):
        store.put(publication_key(state), f"no ar {state}".encode(), "application/json")
    (tmp_path / "ce.json").write_text("antiga", encoding="utf-8")
    code, out = _run(_services(store), "publication", "pull", "--pasta", str(tmp_path))
    assert code == 0, out
    assert {p.name: p.read_text() for p in tmp_path.iterdir()} == {
        "ce.json": "no ar ce",
        "sp.json": "no ar sp",
    }


def test_publication_pull_with_a_state_missing_changes_nothing(tmp_path: Path) -> None:
    store = InMemoryObjectStore()
    store.put(publication_key("ce"), b"no ar", "application/json")
    code, out = _run(_services(store), "publication", "pull", "--pasta", str(tmp_path))
    assert code == 1 and "Erro" in out
    assert list(tmp_path.iterdir()) == []


def test_publication_push_without_local_files() -> None:
    store = InMemoryObjectStore()
    code, out = _run(_services(store), "publication", "push")
    assert code == 1 and "Não achei o arquivo de publicação" in out
    assert store.puts == []


def test_products_publish_then_nothing_new() -> None:
    store = InMemoryObjectStore()
    code, out = _run(_services(store), "products", "publish")
    assert code == 0, out
    assert "Fotos enviadas: nobreak.webp." in out and "Banco: 5 bytes." in out
    assert store.puts == [MEDIA_PREFIX + "nobreak.webp", DATABASE_KEY]
    code, out = _run(_services(store), "products", "publish")
    assert code == 0 and "Fotos enviadas: nenhuma" in out


def test_storage_failure_is_friendly() -> None:
    store = InMemoryObjectStore()
    store.offline = True
    code, out = _run(_services(store), "products", "publish")
    assert code == 1 and "Erro: O armazenamento" in out and "Traceback" not in out


def test_changes_remind_to_publish(tmp_path: Path) -> None:
    photo = tmp_path / "foto.webp"
    photo.write_bytes(WEBP)
    services = _services(InMemoryObjectStore())
    code, out = _run(
        services, "products", "add", "--title", "Outro", "--store", "Loja",
        "--url", "https://meli.la/outro", "--photo", str(photo), "--category", "protecao",
    )  # fmt: skip
    assert code == 0 and REMINDER in out
    assert REMINDER in _run(services, "products", "hide", "1")[1]
