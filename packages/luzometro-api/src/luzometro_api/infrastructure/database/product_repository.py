"""Adaptador de `ProductRepository` (e de `ProductReader`) com SQLAlchemy Core: o mesmo código
no SQLite e no banco oficial (D-039). Erros do banco viram erros do domínio."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import ColumnElement, Connection, Engine, delete, insert, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from luzometro_api.domain.errors import (
    DuplicateProductLinkError,
    ProductNotFoundError,
    ProductStoreUnavailableError,
)
from luzometro_api.domain.products import NewProduct, Product
from luzometro_api.infrastructure.database.rows import changed_row, new_row, to_product, url_key
from luzometro_api.infrastructure.database.tables import products

logger = logging.getLogger(__name__)


def _unavailable(exc: SQLAlchemyError) -> ProductStoreUnavailableError:
    # Só o tipo e a mensagem do driver: os parâmetros (dados do cadastro) não vão para o log.
    logger.error(
        "database.unavailable error=%s detail=%s", type(exc).__name__, getattr(exc, "orig", "")
    )
    return ProductStoreUnavailableError()


class SqlProductRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_active(self) -> list[Product]:
        return self._select(products.c.active.is_(True))

    def list_all(self) -> list[Product]:
        return self._select()

    def get(self, product_id: int) -> Product | None:
        return next(iter(self._select(products.c.id == product_id)), None)

    def find_by_url(self, url: str) -> Product | None:
        return next(iter(self._select(products.c.url_key == url_key(url))), None)

    def add(self, product: NewProduct, now: datetime) -> Product:
        row = new_row(product, now)
        with self._write(product.url, own_id=None) as conn:
            key = conn.execute(insert(products).values(row)).inserted_primary_key
        if key is None:
            raise RuntimeError("o banco não devolveu o número do produto novo")
        return Product(
            id=int(key[0]),
            **vars(product),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def save(self, product: Product) -> Product:
        query = update(products).where(products.c.id == product.id).values(changed_row(product))
        with self._write(product.url, own_id=product.id) as conn:
            if conn.execute(query).rowcount == 0:
                raise ProductNotFoundError(f"Não existe produto com o número {product.id}.")
        return product

    def delete(self, product_id: int) -> None:
        with self._write(None, own_id=product_id) as conn:
            conn.execute(delete(products).where(products.c.id == product_id))

    def _select(self, condition: ColumnElement[bool] | None = None) -> list[Product]:
        query = select(products).order_by(products.c.id)
        if condition is not None:
            query = query.where(condition)
        try:
            with self._engine.connect() as conn:
                return [to_product(row) for row in conn.execute(query).mappings()]
        except SQLAlchemyError as exc:
            raise _unavailable(exc) from exc

    @contextmanager
    def _write(self, url: str | None, own_id: int | None) -> Iterator[Connection]:
        """Uma transação. O índice único do link é a rede de proteção dos casos de uso."""
        try:
            with self._engine.begin() as conn:
                yield conn
        except IntegrityError as exc:
            other = None if url is None else self.find_by_url(url)
            if other is None or other.id == own_id:
                raise  # outra restrição: erro de programação, não de cadastro
            raise DuplicateProductLinkError(f"O produto {other.id} já usa esse link.") from exc
        except SQLAlchemyError as exc:
            raise _unavailable(exc) from exc
