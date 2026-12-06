"""Resposta de /v1/showcase."""

from luzometro_api.domain.showcase import Showcase
from luzometro_api.presentation.paths import photo_path
from luzometro_api.presentation.schemas.base import ApiModel


class ProductOut(ApiModel):
    title: str
    store: str
    url: str
    photo_path: str  # relativo à origem da API: o front junta com o endereço dela


class ShowcaseResponse(ApiModel):
    products: list[ProductOut]
    advertiser_form_url: str | None

    @classmethod
    def from_domain(cls, showcase: Showcase) -> "ShowcaseResponse":
        return cls(
            products=[
                ProductOut(title=p.title, store=p.store, url=p.url, photo_path=photo_path(p.photo))
                for p in showcase.products
            ],
            advertiser_form_url=showcase.advertiser_form_url,
        )
