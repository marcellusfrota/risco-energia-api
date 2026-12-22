"""Casos de uso das distribuidoras de um estado (D-056), com portas falsas."""

import pytest

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.application.use_cases.get_distributor import GetDistributor
from luzometro_api.application.use_cases.list_state_distributors import ListStateDistributors
from luzometro_api.domain.errors import (
    DistributorNotFoundError,
    DistributorPagesUnavailableError,
    SnapshotUnavailableError,
    UnknownStateError,
)
from luzometro_fakes import FakeReader


def test_list_is_alphabetical_with_the_header_numbers(sp_pages_snapshot: Snapshot) -> None:
    result = ListStateDistributors({"sp": FakeReader(sp_pages_snapshot)}).execute("sp")
    # "EDP SP" antes de "Enel SP"
    assert [s.code for s in result.value.items] == ["edp_sp", "enel_sp"]
    first = result.value.items[0]
    assert first.municipalities_with_sheet == 1 and first.municipalities_without_sheet == 1
    assert result.value.data_until == sp_pages_snapshot.meta.forecast.data_until
    assert result.version == sp_pages_snapshot.version


def test_get_distributor_returns_its_page(sp_pages_snapshot: Snapshot) -> None:
    result = GetDistributor({"sp": FakeReader(sp_pages_snapshot)}).execute("sp", "enel_sp")
    assert result.value.name == "Enel SP" and result.version == "s3"


def test_schema_2_has_no_pages_to_list_or_show(sp_snapshot: Snapshot) -> None:
    readers = {"sp": FakeReader(sp_snapshot)}
    with pytest.raises(DistributorPagesUnavailableError):
        ListStateDistributors(readers).execute("sp")
    with pytest.raises(DistributorPagesUnavailableError):
        GetDistributor(readers).execute("sp", "enel_sp")


def test_unknown_state(sp_pages_snapshot: Snapshot) -> None:
    readers = {"sp": FakeReader(sp_pages_snapshot)}
    with pytest.raises(UnknownStateError):
        ListStateDistributors(readers).execute("xx")
    with pytest.raises(UnknownStateError):
        GetDistributor(readers).execute("xx", "enel_sp")


def test_unknown_distributor(sp_pages_snapshot: Snapshot) -> None:
    with pytest.raises(DistributorNotFoundError):
        GetDistributor({"sp": FakeReader(sp_pages_snapshot)}).execute("sp", "enel_rj")


def test_unavailable_data_comes_first() -> None:
    readers = {"sp": FakeReader(None)}
    with pytest.raises(SnapshotUnavailableError):
        ListStateDistributors(readers).execute("sp")
    with pytest.raises(SnapshotUnavailableError):
        GetDistributor(readers).execute("sp", "enel_rj")
