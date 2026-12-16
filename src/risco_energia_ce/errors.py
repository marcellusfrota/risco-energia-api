"""Exceções do projeto. Todas herdam de RiscoEnergiaError."""


class RiscoEnergiaError(Exception):
    """Base de todas as exceções do projeto."""


class SourceUnavailableError(RiscoEnergiaError):
    """Uma fonte pública não respondeu como esperado (rede, HTTP ou formato)."""


class CatalogFormatError(RiscoEnergiaError):
    """A resposta de um catálogo não tem a estrutura esperada."""


class DownloadIntegrityError(RiscoEnergiaError):
    """O arquivo baixado não confere com o tamanho anunciado."""


class DiskBudgetError(RiscoEnergiaError):
    """O download ultrapassaria o orçamento de disco ou o espaço livre."""


class DataSchemaError(RiscoEnergiaError):
    """Os dados não têm a coluna ou o formato que o código espera."""


class PublicationError(RiscoEnergiaError):
    """O arquivo de publicação da API não pôde ser gravado; o anterior continua valendo."""


class RegressionError(RiscoEnergiaError):
    """A cópia de referência ou a regressão do Ceará não pôde ser feita (D-045)."""


class MissingInputError(RiscoEnergiaError):
    """Falta o artefato de uma etapa anterior."""


class SnapshotRejectedError(RiscoEnergiaError):
    """Arquivo anual da ANEEL vazio ou com outro leiaute: a versão anterior continua."""
