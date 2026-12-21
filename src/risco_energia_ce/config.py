"""Caminhos, orçamento de disco e constantes das fontes."""

from datetime import date
from pathlib import Path

from risco_energia_ce import __version__
from risco_energia_ce.regions import CE

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
CONFIG_DIR = PROJECT_ROOT / "config"
REPORTS_DIR = PROJECT_ROOT / "reports"
SOURCES_MANIFEST = CONFIG_DIR / "sources.yaml"
SOURCES_REPORT = REPORTS_DIR / "f0_1_sources.md"
DOWNLOADS_RECORD = CONFIG_DIR / "downloads.yaml"
INTERIM_DIR = DATA_DIR / "interim"
EXTRACT_COUNTS = REPORTS_DIR / "f0_2_extract_counts.json"
SCHEMA_REPORT = REPORTS_DIR / "schema_diff_2025_2026.md"
COLUMN_INVENTORY = REPORTS_DIR / "f0_2_column_inventory.json"
TRECHOS_PATH = INTERIM_DIR / "trechos_enel_ce.parquet"
FEEDER_EVENTS_PATH = INTERIM_DIR / "eventos_alimentador_enel_ce.parquet"
EVENTS_PATH = INTERIM_DIR / "eventos_enel_ce.parquet"
EVENT_COUNTS = REPORTS_DIR / "f0_3_contagens.json"
EVENTS_REPORT = REPORTS_DIR / "f0_3_eventos.md"
PROCESSED_DIR = DATA_DIR / "processed"
CIRCUITS_PATH = INTERIM_DIR / "bdgd_ctmt_enel_ce_2025-12-31.parquet"
JOIN_AUDIT_PATH = PROCESSED_DIR / "join_audit.parquet"
JOIN_METRICS = REPORTS_DIR / "join_metrics.json"
JOIN_REPORT = REPORTS_DIR / "f0_4_juncao.md"
BDGD_REFERENCE_YEAR = 2025
CIRCUITS_GEO_PATH = PROCESSED_DIR / "circuitos_geo.parquet"
HULLS_PATH = PROCESSED_DIR / "circuitos_envoltorias.gpkg"
GEO_EVIDENCE = REPORTS_DIR / "f0_5_geografia.json"
GEO_REPORT = REPORTS_DIR / "f0_5_granularidade.md"
PREVALENCE = REPORTS_DIR / "f0_6_prevalencia.json"
INMET_RAW_DIR = RAW_DIR / "inmet"
WEATHER_EVIDENCE = REPORTS_DIR / "c2_meteorologia.json"
WEATHER_REPORT = REPORTS_DIR / "c2_meteorologia.md"
# Dia de teste da rota de observações (dentro do período de estudo).
INMET_PROBE_DAY = "2025-03-01"

# C2: chuva diária dos postos pluviométricos da FUNCEME (D-009).
FUNCEME_RAW_DIR = RAW_DIR / "funceme"
FUNCEME_SNAPSHOT_RECORD = CONFIG_DIR / "funceme_chuva.json"
RAIN_DAILY_PATH = INTERIM_DIR / "funceme_chuva_diaria.parquet"
RAIN_STATIONS_PATH = INTERIM_DIR / "funceme_postos.parquet"
RAIN_EVIDENCE = REPORTS_DIR / "c2_funceme_chuva.json"
RAIN_REPORT = REPORTS_DIR / "c2_funceme_chuva.md"
# Período com dados de interrupção (o mesmo da F0.6); fim exclusivo.
RAIN_WINDOW: tuple[str, str] = ("2025-01-01", "2026-10-01")
# Completude mínima para um posto entrar na cobertura por circuito.
RAIN_MIN_COMPLETENESS = 0.9
# Hora local do Ceará (UTC−3, sem horário de verão), para datar o retrato baixado.
LOCAL_UTC_OFFSET_HOURS = -3

# Fase 1 (docs/fase1_benchmark.md): painel circuito-dia e benchmark.
PANEL_PATH = PROCESSED_DIR / "painel_circuito_dia.parquet"
PANEL_COUNTS = REPORTS_DIR / "f1_painel.json"
BENCHMARK_EVIDENCE = REPORTS_DIR / "f1_baselines.json"
BENCHMARK_REPORT = REPORTS_DIR / "f1_baselines.md"
PANEL_WINDOW: tuple[str, str] = ("2018-01-01", "2026-10-01")
# Página da distribuidora (D-056): a série e a qualidade dos dados começam no painel.
DISTRIBUTOR_SERIES_FIRST_YEAR = 2018
TRECHOS_HISTORY_PATH = INTERIM_DIR / "trechos_enel_ce_historico.parquet"
HISTORY_EVIDENCE = REPORTS_DIR / "f1_historico.json"
HISTORY_REPORT = REPORTS_DIR / "f1_historico.md"
RAIN_FEATURES_PATH = PROCESSED_DIR / "chuva_circuito_dia.parquet"
RAIN_FEATURES_COUNTS = REPORTS_DIR / "f1_chuva_variaveis.json"
# Postos atribuídos ao circuito: dentro da envoltória ampliada por esta distância.
RAIN_BUFFER_KM = 5.0
# Vento diário das PCDs da FUNCEME (D-016).
PCD_RAW_DIR = RAW_DIR / "funceme_pcd"
PCD_CATALOG = PCD_RAW_DIR / "estacoes.json"
PCD_SENSORS = PCD_RAW_DIR / "sensores_por_estacao.json"
PCD_DAILY_DIR = PCD_RAW_DIR / "diario"
PCD_REGISTRY = PCD_RAW_DIR / "diario_registro.jsonl"
# Temperatura do ar das mesmas estações (D-029): respostas brutas e registro próprios.
PCD_TEMP_DIR = PCD_RAW_DIR / "temperatura"
PCD_TEMP_REGISTRY = PCD_RAW_DIR / "temperatura_registro.jsonl"
TEMP_DAILY_PATH = INTERIM_DIR / "funceme_temperatura_diaria.parquet"
TEMP_COUNTS = REPORTS_DIR / "f1_temperatura.json"
# Curva de carga horária do ONS (D-032, licença CC-BY): pico diário do subsistema Nordeste.
ONS_RAW_DIR = RAW_DIR / "ons"
ONS_LOAD_RECORD = CONFIG_DIR / "ons_curva_carga.json"
ONS_LOAD_YEARS: tuple[int, ...] = tuple(range(2019, 2027))
ONS_LOAD_DAILY_PATH = INTERIM_DIR / "ons_carga_diaria_nordeste.parquet"
WIND_YEARS: tuple[int, ...] = tuple(range(2018, 2027))
WIND_DAILY_PATH = INTERIM_DIR / "funceme_vento_diario.parquet"
WIND_STATIONS_PATH = INTERIM_DIR / "funceme_vento_estacoes.parquet"
WIND_FEATURES_PATH = PROCESSED_DIR / "vento_circuito_dia.parquet"
WIND_FEATURES_COUNTS = REPORTS_DIR / "f1_vento_variaveis.json"
# Referência do percentil de cada estação: vento antes da validação (o vento não tem atraso
# de publicação como as interrupções, então dez/2025 já é conhecido em 01/01/2026).
WIND_REFERENCE_END = "2026-01-01"
WIND_BUFFER_KM = 10.0
HORIZONS_EVIDENCE = REPORTS_DIR / "f1_horizontes.json"
HORIZONS_REPORT = REPORTS_DIR / "f1_horizontes.md"
# Avaliação única do holdout (docs/fase1_benchmark.md §7.1). O JSON existir = já avaliado.
HOLDOUT_EVIDENCE = REPORTS_DIR / "f1_holdout.json"
HOLDOUT_REPORT = REPORTS_DIR / "f1_holdout.md"
HOLDOUT_HORIZONS_REPORT = REPORTS_DIR / "f1_holdout_horizontes.md"
HOLDOUT_DAILY_REPORT = REPORTS_DIR / "f1_holdout_diario.md"

# Ficha de confiabilidade (D-013). Ano de referência completo e fora da validação; o
# município vem de 2026 até junho (antes do holdout).
RELIABILITY_PERIOD: tuple[str, str] = ("2025-01-01", "2026-01-01")
RELIABILITY_MUNICIPALITY_PERIOD: tuple[str, str] = ("2026-01-01", "2026-07-01")
RELIABILITY_CIRCUITS_PATH = PROCESSED_DIR / "ficha_circuitos_2025.parquet"
RELIABILITY_MUNICIPALITIES_PATH = PROCESSED_DIR / "ficha_municipios_2025.parquet"
RELIABILITY_EVIDENCE = REPORTS_DIR / "produto_ficha_2025.json"
RELIABILITY_REPORT = REPORTS_DIR / "produto_ficha_2025.md"

# Protótipo estático da ficha (D-018, D-019, D-020). Fica em data/ (fora do Git): publicar é
# decisão do usuário. As chances valem a partir da data em que a página é gerada; a ficha
# cobre os 12 meses mais recentes e o padrão dos meses usa os anos completos desde 2018.
SITE_DIR = DATA_DIR / "site"
SITE_MIN_UC = 50
SITE_PROFILE_FIRST_YEAR = 2018
# Ficha de SP (D-054 §5.4): só meses a partir de jan/2026. Até 2025 a Elektro publica códigos
# de alimentador que só casam em cerca de 60% dos trechos (docs/pendencias.md).
SP_SHEET_FIRST_MONTH = date(2026, 1, 1)

# Vitrine da aba Produtos (D-037): mantida à mão, fora do Git (as fotos são da loja).
VITRINE_DIR = DATA_DIR / "vitrine"
VITRINE_FILE = VITRINE_DIR / "vitrine.json"
VITRINE_MAX_TITLE_CHARS = 120
VITRINE_MAX_STORE_CHARS = 30
VITRINE_MAX_PHOTO_BYTES = 500 * 1024  # acima disso, só aviso

# Quadra chuvosa do Ceará (FUNCEME): fevereiro a maio.
QUADRA_CHUVOSA: tuple[int, ...] = (2, 3, 4, 5)
# Contexto ENSO (D-010, D-028): página do índice RONI do CPC/NOAA salva em data/raw/cpc_roni/
# (roni_AAAA-MM-DD.html), normal climatológica da OMM para a chuva e anos completos de
# interrupções para a referência mensal.
CPC_RONI_DIR = RAW_DIR / "cpc_roni"
RAIN_NORMAL_YEARS: tuple[int, int] = (1991, 2020)
OUTAGE_REFERENCE_YEARS: tuple[int, int] = (2018, 2025)
ENSO_EVIDENCE = REPORTS_DIR / "f1_enso.json"
ENSO_REPORT = REPORTS_DIR / "f1_enso.md"
IBGE_MUNICIPALITIES = RAW_DIR / "ibge" / "municipios_ce.json"

# Intermediários que servidores de fontes públicas deixam de enviar na cadeia TLS, fixados
# pelo sha256 do certificado (DER). Obtidos pela URL "CA Issuers" (AIA) do próprio
# certificado do servidor e conferidos com `openssl verify` contra as raízes do certifi
# (D-009). Válido até 2030-08-23.
PINNED_INTERMEDIATES: tuple[tuple[Path, str], ...] = (
    (
        CONFIG_DIR / "certs" / "amazon_rsa_2048_m01.pem",
        "5338ebec8fb2ac60996126d3e76aa34fd0f3318ac78ebb7ac8f6f1361f484b33",
    ),
)

# Orçamento padrão de dados brutos + cache. Acima disso, perguntar ao usuário.
DISK_BUDGET_BYTES = 5_000_000_000

USER_AGENT = f"risco-energia-ce/{__version__} (pesquisa open source)"
HTTP_TIMEOUT_S = 60.0

# Catálogo CKAN da ANEEL.
CKAN_API_URL = "https://dadosabertos.aneel.gov.br/api/3/action"
CKAN_DATASET_PAGE_URL = "https://dadosabertos.aneel.gov.br/dataset"
CKAN_INTERRUPTIONS_DATASET = "interrupcoes-de-energia-eletrica-nas-redes-de-distribuicao"
CKAN_OCCURRENCES_DATASET = "ocorrencias-emergenciais-nas-redes-de-distribuicao"
CKAN_BDGD_DATASET = "base-de-dados-geografica-da-distribuidora-bdgd"

# A BDGD não tem arquivos no CKAN: o recurso do CKAN aponta para o ArcGIS Hub da ANEEL,
# com um File Geodatabase por distribuidora e data de referência (verificado em 2026-11-30).
ARCGIS_HUB_SEARCH_URL = (
    "https://dadosabertos-aneel.opendata.arcgis.com/api/search/v1/collections/all/items"
)
# Endpoint "Item Data" da API REST do ArcGIS: devolve o arquivo de um item público.
# A busca do Hub não traz link de download, então o URL é montado por este endpoint
# documentado e conferido por HEAD (Content-Disposition com o nome do item).
ARCGIS_SHARING_URL = "https://www.arcgis.com/sharing/rest"
# A Enel CE é a única distribuidora do Ceará (regions.CE, D-045).
_CE_DISTRIBUTOR = CE.distributors[0]
BDGD_HUB_QUERY = _CE_DISTRIBUTOR.bdgd_hub_query
BDGD_DISTRIBUTOR_TAG = _CE_DISTRIBUTOR.bdgd_tag

STUDY_YEARS: tuple[int, ...] = (2025, 2026)
# Anos anteriores de interrupções, só para treino (D-015, aprovado em 2026-12-01). Validação
# e holdout não mudam. Marcados como opcionais no manifesto. O arquivo de 2017 do catálogo
# não tem linhas da Enel CE (auditoria de 2026-12-01), então o histórico começa em 2018.
HISTORY_YEARS: tuple[int, ...] = tuple(range(2018, 2025))

# CNPJ da Companhia Energética do Ceará (sigla ENEL CE), lido dos arquivos de interrupções
# de 2025 e 2026: um único CNPJ, sigla e nome para todas as linhas do agente (F0.2).
DISTRIBUTOR_CNPJ = _CE_DISTRIBUTOR.cnpj
DISTRIBUTOR_SLUG = _CE_DISTRIBUTOR.slug
# BDGD de 2025-12-31 é a mais recente publicada; não há base de 2026 (verificado em 2026-11-30).
BDGD_SELECTED_DATES: tuple[str, ...] = ("2025-12-31",)
# Base do início de 2025, útil para eventos do começo do ano; download depende do orçamento.
BDGD_OPTIONAL_DATES: tuple[str, ...] = ("2024-12-31",)

# Perspectiva da quadra chuvosa (D-031; spec de 2026-12-03). 2018 fica fora das quadras de
# referência: 23% das horas da quadra vieram sem causa.
OUTLOOK_REFERENCE_YEARS = (2019, 2026)
OUTLOOK_TARGET_YEAR = 2027
OUTLOOK_EVIDENCE = REPORTS_DIR / "f2_quadra_2027.json"
OUTLOOK_REPORT = REPORTS_DIR / "f2_quadra_2027.md"

# Rotina diária do produto (D-036). O produto tem dados próprios em data/produto/; os
# artefatos da pesquisa (painel, trechos, relatórios) ficam congelados e só são lidos.
PRODUCT_DIR = DATA_DIR / "produto"
PRODUCT_RAW_DIR = PRODUCT_DIR / "raw"
PRODUCT_STATE = PRODUCT_DIR / "estado.json"
PRODUCT_RUNS = PRODUCT_DIR / "execucoes.jsonl"
PRODUCT_LOG_DIR = PRODUCT_DIR / "logs"
PRODUCT_LOCK = PRODUCT_DIR / "update.lock"
PRODUCT_TRECHOS = PRODUCT_DIR / "trechos_enel_ce.parquet"
PRODUCT_PANEL = PRODUCT_DIR / "painel_circuito_dia.parquet"
# Dados do produto de SP (D-054 §5.3): pasta própria; a pesquisa fica intocada.
PRODUCT_SP_DIR = PRODUCT_DIR / "sp"
# DuckDB na montagem e na publicação de SP. Com os limites da pesquisa (4 GB, 6 fios) a
# montagem passava da RAM livre desta máquina e o Windows esticava o arquivo de paginação
# no C: (2026-12-16: o vigia parou a montagem com 2,0 GB livres). Com menos memória o
# DuckDB despeja o excedente em `.tmp`, que é apagado ao fechar a conexão.
PRODUCT_SP_MEMORY_LIMIT = "2GB"
PRODUCT_SP_THREADS = 4
# Arquivo de publicação lido pela API (D-038): o contrato entre o pipeline e a API.
PUBLICATION_DIR = PRODUCT_DIR / "publicacao"
# Ajuste guardado do modelo de chance (D-054 §5.8), por estado e horizonte. Apagar a pasta
# só força um treino novo.
PRODUCT_FITS_DIR = PRODUCT_DIR / "modelos"
# Anos que a rotina incorpora sozinha: os de esquema conferido (F0.2). Um ano novo no
# catálogo vira aviso até o esquema dele ser conferido.
PRODUCT_YEARS: tuple[int, ...] = STUDY_YEARS
# Uma execução que travou sem apagar o lock libera a próxima depois deste prazo.
PRODUCT_LOCK_STALE_HOURS = 6

# Fase 2 (D-045): cópia de referência do Ceará e evidência da regressão (desenho §4.3).
REFERENCE_CE_DIR = DATA_DIR / "referencia_ce"
CE_REGRESSION_EVIDENCE = REPORTS_DIR / "regressao_ce.json"
AUDIT_YEARS: tuple[int, ...] = tuple(range(2018, 2027))
# Exceção aprovada pelo usuário em 2026-12-15 (D-045): pico de cerca de 6 GB em data/raw
# durante a BDGD de SP, uma distribuidora por vez.
AUDIT_PEAK_BUDGET_BYTES = 6_000_000_000
