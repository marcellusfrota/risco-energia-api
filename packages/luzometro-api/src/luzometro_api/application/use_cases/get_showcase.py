"""Vitrine da aba Produtos (D-037), lida do cadastro de produtos (D-039).

Não depende do arquivo de publicação: dados de risco e dados comerciais ficam separados
(SPECS §2, princípio 9).
"""

from luzometro_api.application.ports import ProductReader
from luzometro_api.application.snapshot import Versioned
from luzometro_api.domain.products import build_showcase
from luzometro_api.domain.showcase import Showcase, showcase_version


class GetShowcase:
    def __init__(self, products: ProductReader, advertiser_form_url: str | None) -> None:
        self._products = products
        self._form = advertiser_form_url

    def execute(self) -> Versioned[Showcase]:
        showcase = build_showcase(self._products.list_active(), self._form)
        return Versioned(showcase, showcase_version(showcase))
