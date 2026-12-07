"""Cópia consistente do banco SQLite dos produtos, para publicar no bucket (D-040).

Usa a função de backup do próprio SQLite: a cópia sai inteira mesmo com o banco em uso. O modo
de diário volta para `DELETE`, para a Lambda abrir a cópia só para leitura.
"""

import logging
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from luzometro_api.domain.errors import ProductStoreUnavailableError
from luzometro_api.infrastructure.database.engine import sqlite_file

logger = logging.getLogger(__name__)

NOT_SQLITE = "A publicação da vitrine precisa do banco SQLite em arquivo (LUZOMETRO_DATABASE_URL)."


def export_sqlite(url: str) -> bytes:
    """Raises:
    ProductStoreUnavailableError: a URL não é de SQLite em arquivo ou o banco não abre.
    """
    try:
        source = sqlite_file(url)
    except ValueError as exc:
        raise ProductStoreUnavailableError(NOT_SQLITE) from exc
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "copia.db"
        try:
            with (
                closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)) as src,
                closing(sqlite3.connect(target)) as copy,
            ):
                src.backup(copy)
                copy.execute("PRAGMA journal_mode=DELETE")
        except sqlite3.Error as exc:
            logger.error("database.export_failed error=%s", exc)
            raise ProductStoreUnavailableError() from exc
        return target.read_bytes()
