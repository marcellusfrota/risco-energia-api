"""Erros do domínio. A camada de apresentação os converte em respostas HTTP."""

from typing import ClassVar


class LuzometroError(Exception):
    """Base dos erros da API. `code` é estável (o front decide por ele); `message` é para o
    público, em pt-BR."""

    code: ClassVar[str] = "error"
    default_message: ClassVar[str] = "Algo deu errado do nosso lado."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class SnapshotUnavailableError(LuzometroError):
    code = "data_unavailable"
    default_message = "Os dados não estão disponíveis agora. Tente de novo em alguns minutos."


class ForecastRecordUnavailableError(LuzometroError):
    """Falta o registro das chances por circuito da publicação (só no envio, D-066)."""

    code = "forecast_record_unavailable"
    default_message = "As chances por circuito não foram guardadas."


class InvalidMunicipalityCodeError(LuzometroError):
    code = "invalid_municipality_code"
    default_message = "O código do município tem 7 dígitos (código do IBGE)."


class MunicipalityNotFoundError(LuzometroError):
    code = "municipality_not_found"
    default_message = "Não achamos esse município."


class UnknownStateError(LuzometroError):
    code = "unknown_state"
    default_message = "Este estado não está no Luzômetro."


class MunicipalityWithoutSheetError(LuzometroError):
    """A cidade existe no arquivo do estado, mas sem ficha própria (D-054); o motivo está na
    lista de cidades do estado."""

    code = "municipality_without_sheet"
    default_message = "Esta cidade não tem ficha própria."


class DistributorPagesUnavailableError(LuzometroError):
    """O arquivo do estado ainda está no esquema 2, sem as páginas (D-056)."""

    code = "distributor_pages_unavailable"
    default_message = "As páginas das distribuidoras ainda não estão publicadas para este estado."


class DistributorNotFoundError(LuzometroError):
    code = "distributor_not_found"
    default_message = "Não achamos essa distribuidora neste estado."


class PhotoNotFoundError(LuzometroError):
    code = "photo_not_found"
    default_message = "Foto não encontrada."


class InvalidProductError(LuzometroError):
    code = "invalid_product"
    default_message = "Produto inválido."


class InvalidPhotoError(LuzometroError):
    code = "invalid_photo"
    default_message = "A foto precisa ser WebP, JPEG ou PNG."


class ProductNotFoundError(LuzometroError):
    code = "product_not_found"
    default_message = "Produto não encontrado."


class DuplicateProductLinkError(LuzometroError):
    code = "duplicate_product_link"
    default_message = "Já existe um produto com esse link."


class ProductStoreUnavailableError(LuzometroError):
    """O cadastro de produtos não respondeu (banco fora do ar ou sem as tabelas)."""

    code = "showcase_unavailable"
    default_message = "A vitrine não está disponível agora. Tente de novo em alguns minutos."


class StorageUnavailableError(LuzometroError):
    """O bucket de dados (S3, D-040) não respondeu, recusou o pedido ou não foi configurado."""

    code = "storage_unavailable"
    default_message = "O armazenamento de arquivos não respondeu. Tente de novo em alguns minutos."


class StoredObjectNotFoundError(LuzometroError):
    code = "stored_object_not_found"
    default_message = "O arquivo não está no armazenamento."


class BundleIntegrityError(LuzometroError):
    """O conjunto de arquivos da rotina (D-066) não confere: conteúdo, caminho ou índice."""

    code = "bundle_integrity"
    default_message = "O conjunto de arquivos da rotina não confere."
