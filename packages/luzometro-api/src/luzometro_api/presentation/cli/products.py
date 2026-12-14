"""`luzometro-admin products ...`: cadastro dos produtos da vitrine."""

from pathlib import Path
from typing import Annotated

import typer

from luzometro_api.application.use_cases.products.add_product import AddProduct, ProductInput
from luzometro_api.application.use_cases.products.common import SavedProduct
from luzometro_api.application.use_cases.products.manage_products import (
    ListProducts,
    RemoveProduct,
    SetProductActive,
)
from luzometro_api.application.use_cases.products.update_product import ProductEdit, UpdateProduct
from luzometro_api.domain.categories import CATEGORY_SLUGS
from luzometro_api.domain.products import Product
from luzometro_api.presentation.cli.import_vitrine import add_import_command
from luzometro_api.presentation.cli.publish_products import add_publish_command
from luzometro_api.presentation.cli.services import (
    PUBLISH_REMINDER,
    AdminServices,
    friendly_errors,
    read_file,
)

Id = Annotated[int, typer.Argument(help="Número do produto (veja `products list`).")]
CATEGORY_HELP = f"Categoria do filtro: {', '.join(CATEGORY_SLUGS)}."


def describe(p: Product) -> str:
    state = "visível" if p.active else "oculto"
    return (
        f"{p.id:>4}  {state:<7}  posição {p.position:<3} {p.store}: {p.title}\n"
        f"      {p.category}  {p.url}"
    )


def _report(saved: SavedProduct, verb: str) -> None:
    typer.echo(f"Produto {saved.product.id} {verb}.\n{describe(saved.product)}")
    for warning in saved.warnings:
        typer.echo(f"Aviso: {warning}")
    typer.echo(PUBLISH_REMINDER)


def build_products_cli(services: AdminServices) -> typer.Typer:
    cli = typer.Typer(no_args_is_help=True, help="Produtos da vitrine (aba Produtos).")
    repo, photos = services.products, services.photos

    @cli.command("list")
    def list_products() -> None:
        """Lista todos os produtos, visíveis e ocultos, na ordem da vitrine."""
        with friendly_errors():
            products = ListProducts(repo).execute()
        typer.echo("\n".join(describe(p) for p in products) or "Nenhum produto cadastrado.")

    @cli.command("add")
    def add(
        title: Annotated[str, typer.Option(help="Título exibido (até 120 caracteres).")],
        store: Annotated[str, typer.Option(help="Nome da loja na etiqueta (até 30).")],
        url: Annotated[str, typer.Option(help="Link do produto, exatamente como fornecido.")],
        photo: Annotated[Path, typer.Option(help="Arquivo da foto (WebP, JPEG ou PNG).")],
        category: Annotated[str, typer.Option(help=CATEGORY_HELP)],
        position: Annotated[int | None, typer.Option(help="Posição na vitrine.")] = None,
    ) -> None:
        """Cadastra um produto (visível)."""
        data = ProductInput(title, store, url, read_file(photo), category, position)
        with friendly_errors():
            _report(AddProduct(repo, photos).execute(data), "cadastrado")

    @cli.command("edit")
    def edit(
        product_id: Id,
        title: Annotated[str | None, typer.Option()] = None,
        store: Annotated[str | None, typer.Option()] = None,
        url: Annotated[str | None, typer.Option()] = None,
        photo: Annotated[Path | None, typer.Option()] = None,
        position: Annotated[int | None, typer.Option()] = None,
        category: Annotated[str | None, typer.Option(help=CATEGORY_HELP)] = None,
    ) -> None:
        """Muda só os campos informados."""
        content = read_file(photo) if photo is not None else None
        edit_data = ProductEdit(title, store, url, content, position, category=category)
        with friendly_errors():
            _report(UpdateProduct(repo, photos).execute(product_id, edit_data), "atualizado")

    @cli.command("hide")
    def hide(product_id: Id) -> None:
        """Tira o produto da vitrine sem apagar o cadastro."""
        with friendly_errors():
            typer.echo(describe(SetProductActive(repo).execute(product_id, active=False)))
        typer.echo(PUBLISH_REMINDER)

    @cli.command("show")
    def show(product_id: Id) -> None:
        """Volta a mostrar um produto oculto."""
        with friendly_errors():
            typer.echo(describe(SetProductActive(repo).execute(product_id, active=True)))
        typer.echo(PUBLISH_REMINDER)

    @cli.command("remove")
    def remove(
        product_id: Id,
        yes: Annotated[bool, typer.Option("--yes", help="Não pede confirmação.")] = False,
    ) -> None:
        """Apaga o produto (e a foto, se nenhum outro a usa)."""
        if not yes:
            typer.confirm(f"Apagar o produto {product_id}?", abort=True)
        with friendly_errors():
            removed = RemoveProduct(repo, photos).execute(product_id)
        typer.echo(f"Produto {removed.id} apagado: {removed.title}")
        typer.echo(PUBLISH_REMINDER)

    add_import_command(cli, services)
    add_publish_command(cli, services)
    return cli
