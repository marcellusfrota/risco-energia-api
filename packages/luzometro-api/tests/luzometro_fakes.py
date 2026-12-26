"""Portas falsas para os testes da API (sem disco, sem rede)."""

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from luzometro_api.application.bundle import BundleEntry
from luzometro_api.application.history import ForecastRecord
from luzometro_api.application.publishing import LocalPublication, StoredObject
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.domain.errors import (
    ForecastRecordUnavailableError,
    ProductStoreUnavailableError,
    SnapshotUnavailableError,
    StorageUnavailableError,
    StoredObjectNotFoundError,
)
from luzometro_api.domain.products import NewProduct, Product

FRONT = "http://localhost:5173"  # origem do front nos testes de CORS
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
# Começos mínimos de arquivos válidos de cada tipo (assinaturas).
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 20
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 20
FORM = "https://docs.google.com/forms/d/e/exemplo/viewform"
NOBREAK = NewProduct(
    title="Nobreak 600 VA",
    store="Mercado Livre",
    url="https://meli.la/exemplo",
    photo="nobreak.webp",
    category="energia-de-reserva",
    position=0,
)


class FakeReader:
    def __init__(self, snapshot: Snapshot | None) -> None:
        self.snapshot = snapshot
        self.calls = 0

    def read(self) -> Snapshot:
        self.calls += 1
        if self.snapshot is None:
            raise SnapshotUnavailableError()
        return self.snapshot


class FakePhotos:
    """Biblioteca de fotos em memória (leitura e gravação)."""

    def __init__(self, photos: dict[str, bytes] | None = None) -> None:
        self.photos = dict(photos or {})
        self.calls = 0

    def read_photo(self, name: str) -> bytes | None:
        self.calls += 1
        return self.photos.get(name)

    def save_photo(self, name: str, content: bytes) -> None:
        self.photos[name] = content

    def delete_photo(self, name: str) -> None:
        self.photos.pop(name, None)


class InMemoryProducts:
    """Repositório de produtos em memória, com ids como um banco daria."""

    def __init__(self) -> None:
        self.rows: dict[int, Product] = {}
        self._next_id = 1

    def list_active(self) -> list[Product]:
        return [p for p in self.rows.values() if p.active]

    def list_all(self) -> list[Product]:
        return list(self.rows.values())

    def get(self, product_id: int) -> Product | None:
        return self.rows.get(product_id)

    def find_by_url(self, url: str) -> Product | None:
        return next((p for p in self.rows.values() if p.url == url), None)

    def add(self, product: NewProduct, now: datetime) -> Product:
        saved = Product(self._next_id, **vars(product), created_at=now, updated_at=now)
        self.rows[saved.id] = saved
        self._next_id += 1
        return saved

    def save(self, product: Product) -> Product:
        assert product.id in self.rows
        self.rows[product.id] = replace(product)
        return product

    def delete(self, product_id: int) -> None:
        self.rows.pop(product_id, None)


def products_with(*items: NewProduct) -> InMemoryProducts:
    repo = InMemoryProducts()
    for item in items:
        repo.add(item, NOW)
    return repo


class OfflineProducts(InMemoryProducts):
    """Banco fora do ar."""

    def list_active(self) -> list[Product]:
        raise ProductStoreUnavailableError()

    def list_all(self) -> list[Product]:
        raise ProductStoreUnavailableError()


class InMemoryObjectStore:
    """Bucket em memória: ETag pelo conteúdo, como o S3 faz nos envios simples."""

    def __init__(self) -> None:
        self.objects: dict[str, StoredObject] = {}
        self.content_types: dict[str, str] = {}
        self.fetches: list[tuple[str, str | None]] = []
        self.puts: list[str] = []
        self.offline = False

    def fetch(self, key: str, etag: str | None = None) -> StoredObject | None:
        self.fetches.append((key, etag))
        self._check_online()
        stored = self.objects.get(key)
        if stored is None:
            raise StoredObjectNotFoundError()
        return None if etag == stored.etag else stored

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self._check_online()
        etag = '"' + hashlib.sha256(content).hexdigest()[:32] + '"'
        self.objects[key] = StoredObject(content, etag)
        self.content_types[key] = content_type
        self.puts.append(key)

    def list_keys(self, prefix: str) -> set[str]:
        self._check_online()
        return {key for key in self.objects if key.startswith(prefix)}

    def _check_online(self) -> None:
        if self.offline:
            raise StorageUnavailableError()


class InMemoryBundleStore:
    """Porta `BundleStore` em memória, com versões como as do S3 e registro das gravações."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.fail_after_uploads: int | None = None
        self._versions: dict[tuple[str, str], bytes] = {}
        self._index: tuple[BundleEntry, ...] = ()

    def read_index(self) -> tuple[BundleEntry, ...]:
        return self._index

    def write_index(self, entries: Sequence[BundleEntry]) -> None:
        self.calls.append("write_index")
        self._index = tuple(entries)

    def upload(self, source: Path, key: str) -> str:
        if self.fail_after_uploads is not None:
            if self.fail_after_uploads == 0:
                raise StorageUnavailableError
            self.fail_after_uploads -= 1
        self.calls.append(f"upload {key}")
        version = f"v{len(self._versions) + 1}"
        self._versions[key, version] = source.read_bytes()
        return version

    def download(self, key: str, version_id: str, target: Path) -> None:
        self.calls.append(f"download {key}")
        target.write_bytes(self._versions[key, version_id])

    def corrupt(self, key: str) -> None:
        for stored in [k for k in self._versions if k[0] == key]:
            self._versions[stored] = b"adulterado"


class ManualClock:
    """Relógio que só anda quando o teste manda (segundos)."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class FakeForecastRecords:
    """Chances por circuito locais, por estado."""

    def __init__(self, records: Mapping[str, ForecastRecord] | None = None) -> None:
        self.records = dict(records or {})

    def load(self, state: str) -> ForecastRecord:
        record = self.records.get(state)
        if record is None:
            raise ForecastRecordUnavailableError(f"Não achei as chances de {state}.")
        return record


class FakePublicationSource:
    """Arquivos de publicação locais por estado; o estado que falta não tem arquivo válido."""

    def __init__(self, publications: Mapping[str, LocalPublication] | None = None) -> None:
        self.publications = dict(publications or {})

    def load(self, state: str) -> LocalPublication:
        publication = self.publications.get(state)
        if publication is None:
            raise SnapshotUnavailableError(f"Não achei o arquivo de publicação de {state}.")
        return publication
