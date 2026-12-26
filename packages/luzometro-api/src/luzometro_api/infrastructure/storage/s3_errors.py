"""Erros do SDK da AWS viram erros do domínio, com o código do S3 na mensagem. Credenciais e
conteúdo nunca vão para o log."""

import logging

from botocore.exceptions import ClientError, NoCredentialsError

from luzometro_api.domain.errors import StorageUnavailableError

logger = logging.getLogger(__name__)

NOT_MODIFIED = {"304", "NotModified"}
NOT_FOUND = {"404", "NoSuchKey", "NoSuchVersion", "NotFound"}
NO_CREDENTIALS = (
    "Não achei credenciais da AWS. Configure o perfil (por exemplo, "
    "AWS_PROFILE=luzometro-publicador)."
)


def error_code(exc: ClientError) -> str:
    response = exc.response
    if response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 304:
        return "304"
    return str(response.get("Error", {}).get("Code", ""))


def unavailable(exc: Exception, action: str, key: str) -> StorageUnavailableError:
    if isinstance(exc, NoCredentialsError):
        return StorageUnavailableError(NO_CREDENTIALS)
    detail = error_code(exc) if isinstance(exc, ClientError) else type(exc).__name__
    logger.warning("storage.failed action=%s key=%s detail=%s", action, key, detail)
    return StorageUnavailableError(f"O S3 não atendeu ({action} de {key}): {detail}.")
