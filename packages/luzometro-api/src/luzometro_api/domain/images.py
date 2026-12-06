"""Fotos da vitrine: o tipo vem dos bytes, e o nome, do conteúdo."""

import hashlib

from luzometro_api.domain.errors import InvalidPhotoError

MAX_PHOTO_BYTES = 2 * 1024 * 1024  # acima disso, recusa
SUGGESTED_PHOTO_BYTES = 500 * 1024  # acima disso, só aviso (mesma sugestão da v1)


def image_extension(content: bytes) -> str | None:
    """Extensão pelo começo do arquivo (assinatura), ou None se não for WebP, JPEG ou PNG."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    return None


def photo_name(content: bytes) -> str:
    """Nome estável pelo conteúdo: a mesma foto tem sempre o mesmo nome, e nomes não colidem.

    Raises:
        InvalidPhotoError: arquivo vazio, grande demais ou de tipo não aceito.
    """
    if not content:
        raise InvalidPhotoError("A foto está vazia.")
    if len(content) > MAX_PHOTO_BYTES:
        raise InvalidPhotoError(
            f"A foto tem {len(content) // 1024} KB; o limite é {MAX_PHOTO_BYTES // 1024} KB."
        )
    extension = image_extension(content)
    if extension is None:
        raise InvalidPhotoError()
    return f"{hashlib.sha256(content).hexdigest()[:16]}.{extension}"
