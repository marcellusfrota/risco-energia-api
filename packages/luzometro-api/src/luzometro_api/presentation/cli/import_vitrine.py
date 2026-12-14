"""`luzometro-admin products import-vitrine`: copia a vitrine do site v1 para o banco.

Lê o `vitrine.json` da v1 (D-037): `produtos` com `titulo`, `fornecedor`, `link` e `foto`, que
fica na mesma pasta. Produto com link já cadastrado é pulado; o resto segue (D-039). A v1 não
tinha categorias: todos entram na de `--category`, e cada um se ajusta com `products edit`.
"""

import json
from pathlib import Path
from typing import Annotated, Any

import typer

from luzometro_api.application.use_cases.products.add_product import AddProduct, ProductInput
from luzometro_api.domain.categories import CATEGORY_SLUGS
from luzometro_api.domain.errors import (
    DuplicateProductLinkError,
    LuzometroError,
    ProductStoreUnavailableError,
)
from luzometro_api.presentation.cli.services import (
    PUBLISH_REMINDER,
    AdminServices,
    friendly_errors,
    read_file,
)


def _items(path: Path) -> list[Any]:
    raw = json.loads(read_file(path).decode("utf-8"))
    items = raw.get("produtos") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        typer.echo(f"Erro: {path.name} não tem a lista 'produtos'.", err=True)
        raise typer.Exit(1)
    form = raw.get("formulario_anunciantes")
    if isinstance(form, str):
        typer.echo(f"Formulário de anunciantes: configure LUZOMETRO_ADVERTISER_FORM_URL={form}")
    return items


def _import_one(add: AddProduct, item: Any, folder: Path, category: str) -> str:
    if not isinstance(item, dict) or not isinstance(item.get("foto"), str):
        return "descartado (sem os campos da vitrine)"
    photo = folder / Path(item["foto"]).name
    if not photo.is_file():
        return f"descartado (foto {photo.name} não encontrada)"
    data = ProductInput(
        title=str(item.get("titulo", "")),
        store=str(item.get("fornecedor", "")),
        url=str(item.get("link", "")),
        photo=photo.read_bytes(),
        category=category,
    )
    try:
        saved = add.execute(data)
    except DuplicateProductLinkError:
        return "pulado (link já cadastrado)"
    except ProductStoreUnavailableError:
        raise  # sem banco, nenhum dos próximos entra: para tudo
    except LuzometroError as exc:
        return f"descartado ({exc.message})"
    return f"cadastrado como {saved.product.id}"


def add_import_command(cli: typer.Typer, services: AdminServices) -> None:
    @cli.command("import-vitrine")
    def import_vitrine(
        path: Annotated[Path, typer.Argument(help="Caminho do vitrine.json da v1.")],
        category: Annotated[
            str, typer.Option(help=f"Categoria de todos: {', '.join(CATEGORY_SLUGS)}.")
        ],
    ) -> None:
        """Copia os produtos da vitrine do site v1 para o banco."""
        add = AddProduct(services.products, services.photos)
        items = _items(path)
        with friendly_errors():
            results = [_import_one(add, item, path.parent, category) for item in items]
        for n, result in enumerate(results, start=1):
            typer.echo(f"Produto {n} do arquivo: {result}")
        added = sum(r.startswith("cadastrado") for r in results)
        typer.echo(f"{len(results)} lidos, {added} cadastrados, {len(results) - added} não.")
        if added:
            typer.echo(PUBLISH_REMINDER)
