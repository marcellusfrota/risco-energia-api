"""Portas: o que os casos de uso precisam do mundo de fora. Os adaptadores ficam em
`infrastructure/` e entram pelas raízes de composição (`main.py`, `admin.py`).

Leitura e escrita em portas separadas: a API pública só recebe as de leitura.
"""

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Protocol

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.domain.products import NewProduct, Product

Clock = Callable[[], datetime]


class SnapshotReader(Protocol):
    def read(self) -> Snapshot:
        """O instantâneo mais recente que passou na validação.

        Raises:
            SnapshotUnavailableError: nenhum arquivo válido foi lido até agora.
        """
        ...


# Um leitor por estado, pela sigla em minúsculas ("ce", "sp"), na ordem do produto (D-054).
StateReaders = Mapping[str, SnapshotReader]


class PhotoStore(Protocol):
    def read_photo(self, name: str) -> bytes | None:
        """Bytes da foto da vitrine, ou None se ela não existe."""
        ...


class PhotoLibrary(PhotoStore, Protocol):
    def save_photo(self, name: str, content: bytes) -> None: ...

    def delete_photo(self, name: str) -> None:
        """Apaga a foto; não reclama se ela já não existe."""
        ...


class ProductReader(Protocol):
    def list_active(self) -> list[Product]:
        """Produtos ativos, em qualquer ordem (a ordem é regra do domínio)."""
        ...


class ProductRepository(ProductReader, Protocol):
    def list_all(self) -> list[Product]: ...

    def get(self, product_id: int) -> Product | None: ...

    def find_by_url(self, url: str) -> Product | None: ...

    def add(self, product: NewProduct, now: datetime) -> Product: ...

    def save(self, product: Product) -> Product:
        """Grava todos os campos de um produto que já existe."""
        ...

    def delete(self, product_id: int) -> None: ...
