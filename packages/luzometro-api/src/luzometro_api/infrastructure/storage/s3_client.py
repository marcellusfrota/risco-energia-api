"""Cliente S3 do boto3, com limites de tempo. Credenciais e região seguem as regras da AWS: na
Lambda, a função de execução e `AWS_REGION`; na máquina do usuário, o perfil (`AWS_PROFILE`)."""

from dataclasses import dataclass

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError

from luzometro_api.domain.errors import StorageUnavailableError
from luzometro_api.infrastructure.storage.s3_object_store import S3Client


@dataclass(frozen=True)
class Timeouts:
    connect_s: float
    read_s: float
    attempts: int  # tentativas no total, a primeira incluída


# Na Lambda o pedido inteiro tem 10 s: 2 tentativas de (1 s + 3 s) cabem com folga.
LAMBDA_TIMEOUTS = Timeouts(connect_s=1, read_s=3, attempts=2)
# No envio pela linha de comando, a rede de casa pode ser lenta.
ADMIN_TIMEOUTS = Timeouts(connect_s=10, read_s=60, attempts=3)


def create_s3_client(timeouts: Timeouts) -> S3Client:
    """Raises:
    StorageUnavailableError: a configuração da AWS não carrega (p. ex., perfil inexistente).
    """
    config = Config(
        connect_timeout=timeouts.connect_s,
        read_timeout=timeouts.read_s,
        retries={"mode": "standard", "total_max_attempts": timeouts.attempts},
    )
    try:
        client: S3Client = boto3.session.Session().client("s3", config=config)
    except BotoCoreError as exc:
        message = f"Não consegui carregar a configuração da AWS: {exc}"
        raise StorageUnavailableError(message) from exc
    return client
