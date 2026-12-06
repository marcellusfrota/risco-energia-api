"""Fotos em disco."""

from pathlib import Path

import pytest

from luzometro_api.infrastructure.media.file_photo_library import FilePhotoLibrary
from luzometro_fakes import WEBP


def test_save_read_delete(tmp_path: Path) -> None:
    library = FilePhotoLibrary(tmp_path / "midia")
    library.save_photo("a.webp", WEBP)
    library.save_photo("a.webp", WEBP)  # de novo: nada muda

    assert library.read_photo("a.webp") == WEBP
    assert not list((tmp_path / "midia").glob("*.tmp"))
    library.delete_photo("a.webp")
    library.delete_photo("a.webp")  # já não existe: sem erro
    assert library.read_photo("a.webp") is None


def test_names_cannot_leave_the_folder(tmp_path: Path) -> None:
    (tmp_path / "segredo.webp").write_bytes(b"x")
    library = FilePhotoLibrary(tmp_path / "midia")
    assert library.read_photo("../segredo.webp") is None
    with pytest.raises(ValueError, match="inválido"):
        library.save_photo("../fora.webp", WEBP)
    library.delete_photo("../segredo.webp")
    assert (tmp_path / "segredo.webp").exists()
