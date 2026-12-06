"""Lista dos municípios para a busca e a tabela, em ordem alfabética."""

from luzometro_api.application.ports import SnapshotReader
from luzometro_api.application.snapshot import Versioned
from luzometro_api.domain.municipality import Municipality, name_sort_key


class ListMunicipalities:
    def __init__(self, reader: SnapshotReader) -> None:
        self._reader = reader

    def execute(self) -> Versioned[tuple[Municipality, ...]]:
        snapshot = self._reader.read()
        ordered = sorted(snapshot.municipalities, key=lambda m: (name_sort_key(m.name), m.code))
        return Versioned(tuple(ordered), snapshot.version)
