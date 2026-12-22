"""Injeção: as rotas recebem casos de uso montados sobre as portas guardadas no app.

As implementações concretas das portas entram por `create_app` (raiz de composição em
`main.py`); nada aqui sabe de onde vêm os dados.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from luzometro_api.application.ports import PhotoStore, ProductReader, StateReaders
from luzometro_api.application.use_cases.get_distributor import GetDistributor
from luzometro_api.application.use_cases.get_health import GetHealth
from luzometro_api.application.use_cases.get_meta import GetMeta
from luzometro_api.application.use_cases.get_municipality import GetMunicipality
from luzometro_api.application.use_cases.get_showcase import GetShowcase
from luzometro_api.application.use_cases.get_showcase_photo import GetShowcasePhoto
from luzometro_api.application.use_cases.get_state import GetState
from luzometro_api.application.use_cases.list_municipalities import ListMunicipalities
from luzometro_api.application.use_cases.list_state_distributors import ListStateDistributors
from luzometro_api.application.use_cases.list_state_municipalities import ListStateMunicipalities
from luzometro_api.application.use_cases.list_states import ListStates


@dataclass(frozen=True)
class Services:
    readers: StateReaders  # um por estado (D-054)
    products: ProductReader
    photos: PhotoStore
    advertiser_form_url: str | None


def _services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(_services)]


def health_use_case(s: ServicesDep) -> GetHealth:
    return GetHealth(s.readers)


def meta_use_case(s: ServicesDep) -> GetMeta:
    return GetMeta(s.readers)


def state_use_case(s: ServicesDep) -> GetState:
    return GetState(s.readers)


def list_municipalities_use_case(s: ServicesDep) -> ListMunicipalities:
    return ListMunicipalities(s.readers)


def municipality_use_case(s: ServicesDep) -> GetMunicipality:
    return GetMunicipality(s.readers)


def list_states_use_case(s: ServicesDep) -> ListStates:
    return ListStates(s.readers)


def state_municipalities_use_case(s: ServicesDep) -> ListStateMunicipalities:
    return ListStateMunicipalities(s.readers)


def state_distributors_use_case(s: ServicesDep) -> ListStateDistributors:
    return ListStateDistributors(s.readers)


def distributor_use_case(s: ServicesDep) -> GetDistributor:
    return GetDistributor(s.readers)


def showcase_use_case(s: ServicesDep) -> GetShowcase:
    return GetShowcase(s.products, s.advertiser_form_url)


def showcase_photo_use_case(s: ServicesDep) -> GetShowcasePhoto:
    return GetShowcasePhoto(s.products, s.photos)
