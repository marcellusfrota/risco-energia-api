"""Ficha completa de um município."""

from luzometro_api.application.ports import SnapshotReader
from luzometro_api.application.snapshot import Versioned
from luzometro_api.domain.errors import InvalidMunicipalityCodeError, MunicipalityNotFoundError
from luzometro_api.domain.municipality import Municipality, is_municipality_code


class GetMunicipality:
    def __init__(self, reader: SnapshotReader) -> None:
        self._reader = reader

    def execute(self, code: str) -> Versioned[Municipality]:
        if not is_municipality_code(code):
            raise InvalidMunicipalityCodeError()
        snapshot = self._reader.read()
        municipality = snapshot.find_municipality(code)
        if municipality is None:
            raise MunicipalityNotFoundError()
        return Versioned(municipality, snapshot.version)
