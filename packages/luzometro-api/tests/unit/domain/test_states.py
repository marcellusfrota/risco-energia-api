"""Estados do produto e distribuidoras (D-054)."""

from luzometro_api.domain.distributors import Distributor, DistributorRef, HorizonNotes, Note
from luzometro_api.domain.states import LEGACY_STATE, SUPPORTED_STATES, state_of_municipality


def test_state_comes_from_the_ibge_prefix() -> None:
    assert state_of_municipality("2304400") == "ce"
    assert state_of_municipality("3550308") == "sp"
    assert state_of_municipality("3304557") is None  # Rio de Janeiro: fora do produto


def test_states_of_the_product() -> None:
    assert SUPPORTED_STATES == ("ce", "sp")
    assert LEGACY_STATE == "ce"


def test_distributor_reference_keeps_code_and_name() -> None:
    notes = HorizonNotes(week=(Note("ece", 0.042, 0.03),), month=())
    assert Distributor("edp_sp", "EDP SP", notes).ref == DistributorRef("edp_sp", "EDP SP")
