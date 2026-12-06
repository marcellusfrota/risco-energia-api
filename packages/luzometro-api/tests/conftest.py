"""Fixtures da API. O arquivo de publicação aqui é sintético e pequeno: serve para testar o
código, nunca como evidência sobre os dados."""

import copy
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from luzometro_api.application.ports import ProductReader
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.infrastructure.publication.mapper import to_snapshot
from luzometro_api.infrastructure.publication.schema import PublicationFile
from luzometro_api.presentation.app import create_app
from luzometro_fakes import FORM, FRONT, NOBREAK, FakePhotos, FakeReader, products_with

MONTHS = [0.1, 0.1, 0.15, 0.1, 0.08, 0.06, 0.06, 0.07, 0.05, 0.06, 0.07, 0.1]
CAUSES = [0.5, 0.35, 0.1, 0.05]
HIGHLIGHTS = {"mes_pico": 3, "frac_quadra_chuvosa": 0.43, "causa_principal": 0}
SEASON = {
    "media": 7.0,
    "minimo": 4.8,
    "maximo": 13.3,
    "cenarios": {"tipico": [5.1, 4.0, 6.4], "referencia": [7.0, 7.0, 7.0]},
    "faixa_el_nino": [3.3, 7.5],
}
SEASON_HISTORY_ONLY = {"media": 2.7, "minimo": 2.0, "maximo": 5.0}
CIRCUIT = {
    "codigo": "ABC01C1",
    "uc": 2311,
    "horas": 4.9,
    "interrupcoes": 2.71,
    "dias_relevantes": 5,
    "chance_semana": 0.095,
    "chance_mes": 0.39,
}
CAUSE_TEXTS = [
    {"nome": "Natureza", "exemplos": "raios, vento, árvores e animais", "origem": "da natureza"},
    {"nome": "Problemas na própria rede", "exemplos": "falha", "origem": "da rede"},
    {"nome": "Ações de terceiros", "exemplos": "acidentes", "origem": "de terceiros"},
    {"nome": "Outras causas", "exemplos": "sem classificação", "origem": "de outras causas"},
]


def _municipality(
    code: str, name: str, hours: float, position: int, circuits: list[dict[str, Any]], season: Any
) -> dict[str, Any]:
    return {
        "codigo": code,
        "nome": name,
        "circuitos": len(circuits),
        "uc": 5000 * len(circuits),
        "horas": hours,
        "interrupcoes": 3.5,
        "posicao": position,
        "chance_semana": 0.4,
        "chance_mes": 0.8,
        "meses": MONTHS,
        "causas": CAUSES,
        "lista_circuitos": circuits,
        "quadra": season,
        **HIGHLIGHTS,
    }


PAYLOAD: dict[str, Any] = {
    "versao_esquema": 1,
    "gerado_em": "2026-12-05T13:12:33+00:00",
    "dados": {
        "gerado_em_rotulo": "5 de dezembro de 2026",
        "previsao": {
            "hoje": "2026-12-05",
            "hoje_rotulo": "5 de dezembro de 2026",
            "semana_inicio": "2026-12-07",
            "semana_rotulo": "7 a 13 de dezembro de 2026",
            "mes_inicio": "2027-01-01",
            "mes_rotulo": "janeiro de 2027",
            "dados_ate": "2026-09-30",
            "dados_ate_rotulo": "30 de setembro de 2026",
            "ajuste_ate_rotulo": "30 de setembro de 2026",
            "teste_final": {
                "rotulo": "julho a setembro de 2026",
                "semana": {"prevista": 0.36, "observada": 0.376},
                "mes": {"prevista": 0.693, "observada": 0.73},
            },
        },
        "ficha": {
            "inicio": "2025-10-01",
            "fim_exclusivo": "2026-10-01",
            "rotulo": "outubro de 2025 a setembro de 2026",
            "retido_rotulo": None,
        },
        "perfil_meses": {"anos": 8, "rotulo": "2018 a 2025"},
        "uc_minimo_circuito": 50,
        "nomes_causas": ["Meio ambiente", "Próprias do sistema", "Terceiros", "Outras"],
        "textos_causas": CAUSE_TEXTS,
        "quadra": {
            "ano": 2027,
            "referencia": [2019, 2026],
            "usar_clima": True,
            "quadras_el_nino": 8,
            "primeiro_ano_el_nino": 1983,
            "faixa_chuva_referencia": [-0.183, 0.177],
            "cenarios": [
                {
                    "id": "tipico",
                    "nome": "El Niño típico",
                    "chuva": -0.398,
                    "temperatura": 0.21,
                    "extrapolacao": False,
                    "mecanismos": {"raios": -0.37, "vento e árvores": -0.534},
                }
            ],
        },
        "estado": {
            "municipios": 2,
            "circuitos": 3,
            "uc": 15000,
            "horas": 13.5,
            "interrupcoes": 7.14,
            "horas_mediana_municipios": 16.1,
            "chance_semana": 0.548,
            "chance_mes": 0.923,
            "meses": MONTHS,
            "causas": CAUSES,
            "menos_horas": [{"codigo": "2304400", "nome": "Fortaleza", "horas": 5.0}],
            "mais_horas": [{"codigo": "2300101", "nome": "Abaiara", "horas": 16.9}],
            "quadra": SEASON,
            **HIGHLIGHTS,
        },
        "municipios": [
            _municipality(
                "2304400",
                "Fortaleza",
                5.0,
                2,
                [CIRCUIT, {"codigo": "ABC01C2", "oculto": True}],
                SEASON,
            ),
            _municipality(
                "2300101",
                "Abaiara",
                16.9,
                1,
                [{**CIRCUIT, "codigo": "XYZ01C1"}],
                SEASON_HISTORY_ONLY,
            ),
        ],
    },
}


@pytest.fixture
def payload() -> dict[str, Any]:
    return copy.deepcopy(PAYLOAD)


@pytest.fixture
def snapshot(payload: dict[str, Any]) -> Snapshot:
    return to_snapshot(PublicationFile.model_validate(payload), "v1")


@pytest.fixture
def make_client(snapshot: Snapshot) -> Callable[..., TestClient]:
    def make(
        *,
        available: bool = True,
        origins: tuple[str, ...] = (FRONT,),
        docs_enabled: bool = False,
        products: ProductReader | None = None,
    ) -> TestClient:
        reader = FakeReader(snapshot if available else None)
        photos = FakePhotos({"nobreak.webp": b"RIFF-webp"})
        app = create_app(
            reader,
            products if products is not None else products_with(NOBREAK),
            photos,
            advertiser_form_url=FORM,
            cors_origins=origins,
            docs_enabled=docs_enabled,
        )
        return TestClient(app, raise_server_exceptions=False)

    return make


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()
