"""Vitrine da aba Produtos (D-037): lida de data/vitrine/, validada e copiada para o site.

Regras e validação: desenho 2026-12-05-vitrine-produtos-design.md (fora do repositório). Sem rede:
título, loja, link e foto vêm do usuário (o Mercado Livre recusa acesso automatizado, e
acessos automáticos em links de afiliado podem contar como cliques inválidos). A vitrine
nunca impede a geração do site: todo problema vira aviso.
"""

import json
import logging
import re
import shutil
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from risco_energia_ce.config import (
    VITRINE_MAX_PHOTO_BYTES,
    VITRINE_MAX_STORE_CHARS,
    VITRINE_MAX_TITLE_CHARS,
)

logger = logging.getLogger(__name__)

SITE_PHOTO_DIR = "vitrine"
# Só o nome do arquivo: sem pastas, sem começar por ponto (nada sai de data/vitrine/).
PHOTO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.(?:webp|jpe?g|png)", re.IGNORECASE)


@dataclass(frozen=True)
class Product:
    title: str
    store: str
    link: str
    photo: str  # nome do arquivo em data/vitrine/


@dataclass(frozen=True)
class Vitrine:
    products: tuple[Product, ...]
    form_url: str | None
    read: int
    dropped: dict[str, int] = field(default_factory=dict)  # motivo -> quantidade
    warnings: tuple[str, ...] = ()
    photo_dir: Path | None = None

    def page_data(self) -> dict[str, Any] | None:
        """Dados da página: fotos por caminho relativo (nada é carregado das lojas)."""
        if not self.products and not self.form_url:
            return None
        return {
            "produtos": [
                {
                    "titulo": p.title,
                    "fornecedor": p.store,
                    "link": p.link,
                    "foto": f"{SITE_PHOTO_DIR}/{p.photo}",
                }
                for p in self.products
            ],
            "formulario": self.form_url,
        }


EMPTY_VITRINE = Vitrine(products=(), form_url=None, read=0)


def _is_https(value: object) -> bool:
    return (
        isinstance(value, str)
        and value.startswith("https://")
        and len(value) > len("https://")
        and not any(c.isspace() for c in value)
    )


def _text_ok(value: object, limit: int) -> bool:
    return isinstance(value, str) and 0 < len(value.strip()) <= limit


def _problem(item: object, photo_dir: Path, seen: set[str]) -> str | None:
    """Motivo de descarte do produto, ou None se ele é válido."""
    if not isinstance(item, dict):
        return "não é um objeto"
    if not _text_ok(item.get("titulo"), VITRINE_MAX_TITLE_CHARS):
        return "título vazio ou longo demais"
    if not _text_ok(item.get("fornecedor"), VITRINE_MAX_STORE_CHARS):
        return "loja vazia ou longa demais"
    link = item.get("link")
    if not _is_https(link):
        return "link sem https://"
    if link in seen:
        return "link repetido"
    photo = item.get("foto")
    if not isinstance(photo, str) or not PHOTO_NAME.fullmatch(photo):
        return "nome de foto inválido"
    if not (photo_dir / photo).is_file():
        return "foto não encontrada"
    return None


def _ignored(message: str) -> Vitrine:
    logger.warning("vitrine.ignored reason=%s", message)
    return Vitrine(products=(), form_url=None, read=0, warnings=(message,))


def load_vitrine(path: Path) -> Vitrine:
    """Lê `path` (vitrine.json); as fotos ficam na mesma pasta. Produto inválido sai com o
    motivo; os demais seguem, na ordem do arquivo."""
    if not path.exists():
        logger.info("vitrine.absent path=%s", path)
        return EMPTY_VITRINE
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _ignored(f"vitrine ignorada: {path.name} ilegível ({exc})")
    items = raw.get("produtos") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return _ignored(f"vitrine ignorada: {path.name} sem a lista 'produtos'")

    photo_dir = path.parent
    products: list[Product] = []
    dropped: Counter[str] = Counter()
    warnings: list[str] = []
    seen: set[str] = set()
    for n, item in enumerate(items, start=1):
        reason = _problem(item, photo_dir, seen)
        if reason:
            dropped[reason] += 1
            warnings.append(f"vitrine: produto {n} descartado ({reason})")
            continue
        product = Product(
            title=item["titulo"].strip(),
            store=item["fornecedor"].strip(),
            link=item["link"],
            photo=item["foto"],
        )
        seen.add(product.link)
        size = (photo_dir / product.photo).stat().st_size
        if size > VITRINE_MAX_PHOTO_BYTES:
            warnings.append(
                f"vitrine: a foto do produto {n} tem {size // 1024} KB "
                f"(sugestão: até {VITRINE_MAX_PHOTO_BYTES // 1024} KB)"
            )
        products.append(product)

    form = raw.get("formulario_anunciantes")
    form_url = form if _is_https(form) else None
    if form is not None and form_url is None:
        warnings.append(
            "vitrine: formulário de anunciantes ignorado (o link precisa começar com https://)"
        )
    if items and not products:
        warnings.append("vitrine: nenhum produto válido; a aba Produtos fica de fora")
    logger.info(
        "vitrine.loaded read=%d shown=%d dropped=%s form=%s",
        len(items),
        len(products),
        dict(sorted(dropped.items())),
        form_url is not None,
    )
    return Vitrine(
        products=tuple(products),
        form_url=form_url,
        read=len(items),
        dropped=dict(sorted(dropped.items())),
        warnings=tuple(warnings),
        photo_dir=photo_dir,
    )


def copy_photos(vitrine: Vitrine, site_dir: Path) -> int:
    """Copia para `site_dir/vitrine/` só as fotos dos produtos exibidos."""
    if not vitrine.products or vitrine.photo_dir is None:
        return 0
    target = site_dir / SITE_PHOTO_DIR
    target.mkdir(parents=True, exist_ok=True)
    for p in vitrine.products:
        shutil.copyfile(vitrine.photo_dir / p.photo, target / p.photo)
    logger.info("vitrine.photos_copied count=%d out=%s", len(vitrine.products), target)
    return len(vitrine.products)
