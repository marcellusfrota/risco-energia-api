"""Estados e distribuidoras: o Ceará reproduz as constantes de antes; SP tem 7 distribuidoras."""

import pytest

from risco_energia_ce import config
from risco_energia_ce.geo.circuits import METRIC_CRS
from risco_energia_ce.geo.granularity import CE_IBGE_PREFIX
from risco_energia_ce.normalization.feeder_keys import FEEDER_KEYS, SUBSTATION_FEEDER
from risco_energia_ce.regions import CE, SP, get_region


def test_ce_reproduces_previous_constants() -> None:
    (enel,) = CE.distributors
    assert (enel.slug, enel.cnpj, enel.bdgd_hub_query, enel.bdgd_tag) == (
        "enel_ce",
        "07047251000170",
        "ENEL CE",
        "ENEL_CE",
    )
    assert (
        config.DISTRIBUTOR_SLUG,
        config.DISTRIBUTOR_CNPJ,
        config.BDGD_HUB_QUERY,
        config.BDGD_DISTRIBUTOR_TAG,
    ) == ("enel_ce", "07047251000170", "ENEL CE", "ENEL_CE")
    assert CE.metric_crs == METRIC_CRS
    assert CE.ibge_prefix == CE_IBGE_PREFIX


def test_sp_has_seven_distributors_with_unique_keys() -> None:
    assert len(SP.distributors) == 7
    for attr in ("slug", "agent_acronym", "cnpj", "bdgd_tag"):
        assert len({getattr(d, attr) for d in SP.distributors}) == 7
    assert all(len(d.cnpj) == 14 and d.cnpj.isdigit() for d in SP.distributors)


def test_capital_code_is_in_the_state() -> None:
    for region in (CE, SP):
        assert len(region.capital_ibge) == 7
        assert region.capital_ibge.startswith(region.ibge_prefix)


def test_lookups() -> None:
    assert get_region(" SP ") is SP
    assert SP.distributor("enel_sp").agent_acronym == "ELETROPAULO"
    with pytest.raises(KeyError):
        SP.distributor("enel_ce")
    with pytest.raises(KeyError):
        get_region("rj")


def test_feeder_keys_are_known_and_only_elektro_uses_the_substation() -> None:
    everyone = (*CE.distributors, *SP.distributors)
    assert all(d.feeder_key in FEEDER_KEYS for d in everyone)
    assert [d.slug for d in everyone if d.feeder_key == SUBSTATION_FEEDER] == ["elektro"]


PUBLIC_NAMES = {
    "enel_ce": "Enel CE",
    "enel_sp": "Enel SP",
    "cpfl_paulista": "CPFL Paulista",
    "elektro": "Neoenergia Elektro",
    "edp_sp": "EDP SP",
    "cpfl_piratininga": "CPFL Piratininga",
    "cpfl_santa_cruz": "CPFL Santa Cruz",
    "energisa_sul_sudeste": "Energisa Sul-Sudeste",
}


def test_every_distributor_has_the_aneel_short_name() -> None:
    names = {d.slug: d.public_name for r in (CE, SP) for d in r.distributors}
    assert names == PUBLIC_NAMES
