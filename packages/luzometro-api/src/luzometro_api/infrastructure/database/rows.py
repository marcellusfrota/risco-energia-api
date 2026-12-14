"""Conversão entre as linhas da tabela `products` e o domínio."""

import hashlib
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import RowMapping

from luzometro_api.domain.products import NewProduct, Product


def url_key(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def to_utc(moment: datetime) -> datetime:
    """O banco guarda tudo em UTC. Data sem fuso é erro de programação, não um palpite."""
    if moment.tzinfo is None:
        raise ValueError("data sem fuso horário; use datetime.now(UTC)")
    return moment.astimezone(UTC)


def _from_db(moment: datetime) -> datetime:
    # O SQLite devolve a data sem fuso; ela foi gravada em UTC.
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def to_product(row: RowMapping) -> Product:
    return Product(
        id=row["id"],
        title=row["title"],
        store=row["store"],
        url=row["url"],
        photo=row["photo"],
        category=row["category"],
        position=row["position"],
        active=bool(row["active"]),
        created_at=_from_db(row["created_at"]),
        updated_at=_from_db(row["updated_at"]),
    )


def _content(p: NewProduct | Product) -> dict[str, Any]:
    return {
        "title": p.title,
        "store": p.store,
        "url": p.url,
        "url_key": url_key(p.url),
        "photo": p.photo,
        "category": p.category,
        "position": p.position,
        "active": p.active,
    }


def new_row(product: NewProduct, now: datetime) -> dict[str, Any]:
    moment = to_utc(now)
    return {**_content(product), "created_at": moment, "updated_at": moment}


def changed_row(product: Product) -> dict[str, Any]:
    """Tudo o que pode mudar num produto que já existe (o id e a data de criação, não)."""
    return {**_content(product), "updated_at": to_utc(product.updated_at)}
