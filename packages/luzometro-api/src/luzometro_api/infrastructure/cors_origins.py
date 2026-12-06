"""Origens do front autorizadas pelo CORS: lista explícita, validada ao subir a API.

O front fica em outra origem; o navegador só entrega a resposta se a API autorizar aquela
origem. Uma origem é `esquema://host[:porta]`: sem caminho, sem barra no fim, nunca `*`.
"""

from collections.abc import Iterable
from urllib.parse import urlsplit

_HINT = "Use esquema://host[:porta], sem caminho e sem barra no fim (ex.: https://luzometro.org)."


def _origin(item: str) -> str:
    if "*" in item:
        raise ValueError(
            f"Origem {item!r} recusada: curingas não são aceitos. Liste as origens do front."
        )
    parts = urlsplit(item)
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError(f"Origem {item!r} com porta inválida. {_HINT}") from exc
    ok = (
        parts.scheme in ("http", "https")
        and parts.hostname
        and not (parts.path or parts.query or parts.fragment)
        and parts.username is None
        and parts.password is None
        and not item.endswith(("?", "#"))
    )
    if not ok:
        raise ValueError(f"Origem inválida: {item!r}. {_HINT}")
    host = parts.hostname or ""
    host = f"[{host}]" if ":" in host else host  # IPv6
    return f"{parts.scheme}://{host}" + (f":{port}" if port is not None else "")


def parse_cors_origins(raw: str | Iterable[str]) -> tuple[str, ...]:
    """Lê a lista (texto separado por vírgula ou sequência). Itens vazios são ignorados e
    repetidos aparecem uma vez. Levanta `ValueError` com a origem problemática."""
    items = raw.split(",") if isinstance(raw, str) else raw
    origins = (_origin(item.strip()) for item in items if item.strip())
    return tuple(dict.fromkeys(origins))
