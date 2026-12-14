"""Resposta de /v1/showcase."""

from luzometro_api.domain.showcase import Showcase
from luzometro_api.presentation.paths import photo_path
from luzometro_api.presentation.schemas.base import ApiModel


class ProductOut(ApiModel):
    title: str
    store: str
    url: str
    photo_path: str  # relativo à origem da API: o front junta com o endereço dela
    category: str  # identificador; o rótulo está em `categories`


class CategoryOut(ApiModel):
    slug: str
    label: str


class ShowcaseResponse(ApiModel):
    products: list[ProductOut]
    # Só as categorias que têm produto, na ordem das etiquetas do filtro.
    categories: list[CategoryOut]
    advertiser_form_url: str | None

    @classmethod
    def from_domain(cls, showcase: Showcase) -> "ShowcaseResponse":
        return cls(
            products=[
                ProductOut(
                    title=p.title,
                    store=p.store,
                    url=p.url,
                    photo_path=photo_path(p.photo),
                    category=p.category,
                )
                for p in showcase.products
            ],
            categories=[CategoryOut(slug=c.slug, label=c.label) for c in showcase.categories],
            advertiser_form_url=showcase.advertiser_form_url,
        )
