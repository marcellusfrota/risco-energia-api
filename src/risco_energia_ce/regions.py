"""Estados e distribuidoras (D-045): o estado é parâmetro e a distribuidora, a unidade.

Siglas e CNPJs lidos no arquivo nacional de interrupções da ANEEL (2025 e 2026, com
`trim(SigAgente)`, porque a sigla vem com espaços no fim). Etiquetas da BDGD lidas na busca
do ArcGIS Hub da ANEEL em 2026-12-15. O termo de busca só precisa trazer o item; quem
escolhe é a etiqueta (`sources/discover.select_bdgd_items`).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Distributor:
    slug: str  # identificador curto nos nomes de arquivo
    agent_acronym: str  # SigAgente no arquivo de interrupções, sem espaços nas pontas
    cnpj: str  # 14 dígitos
    bdgd_hub_query: str  # termo de busca no ArcGIS Hub da ANEEL
    bdgd_tag: str  # etiqueta da distribuidora nos itens da BDGD
    # Chave do alimentador até 2025 (normalization/feeder_keys.py): "alimentador" ou
    # "subestacao_alimentador", quando o código só é único junto com a subestação.
    feeder_key: str = "alimentador"
    # Nome curto dos arquivos da BDGD da ANEEL (desenho D-054 §2.4), mostrado na ficha.
    public_name: str = ""


@dataclass(frozen=True)
class Region:
    code: str  # sigla minúscula: pasta e prefixo dos relatórios
    name: str
    ibge_prefix: str  # dois primeiros dígitos do código IBGE dos municípios
    metric_crs: str  # CRS em metros para comprimento e área da rede
    capital_ibge: str  # sem ficha própria para a capital, o estado não vai ao ar (D-049)
    distributors: tuple[Distributor, ...]

    def distributor(self, slug: str) -> Distributor:
        for item in self.distributors:
            if item.slug == slug:
                return item
        raise KeyError(f"Distribuidora {slug!r} não pertence a {self.name}.")


CE = Region(
    code="ce",
    name="Ceará",
    ibge_prefix="23",
    # SIRGAS 2000 / UTM 24S: cobre a longitude do Ceará (-41,4 a -37,2).
    metric_crs="EPSG:31984",
    capital_ibge="2304400",
    distributors=(
        Distributor(
            "enel_ce", "ENEL CE", "07047251000170", "ENEL CE", "ENEL_CE", public_name="Enel CE"
        ),
    ),
)

SP = Region(
    code="sp",
    name="São Paulo",
    ibge_prefix="35",
    # SIRGAS 2000 / UTM 22S. Fator de escala medido com pyproj em 2026-12-15: de 0,99962 a
    # 1,00565 entre -53,0 e -44,2 de longitude (comprimento com erro de até 0,57%; área, 1,1%).
    # A UTM 23S chega a 0,80% no oeste e a policônica do Brasil, a 1,25% no leste.
    metric_crs="EPSG:31982",
    capital_ibge="3550308",
    distributors=(
        Distributor(
            "enel_sp",
            "ELETROPAULO",
            "61695227000193",
            "ENEL SP",
            "ENEL_SP",
            public_name="Enel SP",
        ),
        Distributor(
            "cpfl_paulista",
            "CPFL-PAULISTA",
            "33050196000188",
            "CPFL Paulista",
            "CPFL_PAULISTA",
            public_name="CPFL Paulista",
        ),
        Distributor(
            "elektro",
            "ELEKTRO",
            "02328280000197",
            "Elektro",
            "NEOENERGIA_ELEKTRO",
            feeder_key="subestacao_alimentador",
            public_name="Neoenergia Elektro",
        ),
        Distributor("edp_sp", "EDP SP", "02302100000106", "EDP SP", "EDP_SP", public_name="EDP SP"),
        Distributor(
            "cpfl_piratininga",
            "CPFL-PIRATINING",
            "04172213000151",
            "CPFL Piratininga",
            "CPFL_PIRATININGA",
            public_name="CPFL Piratininga",
        ),
        # O arquivo de interrupções ainda usa a sigla da antiga CPFL Jaguari; a BDGD sai como
        # CPFL Santa Cruz (desenho §2).
        Distributor(
            "cpfl_santa_cruz",
            "CPFL JAGUARI",
            "53859112000169",
            "CPFL Santa Cruz",
            "CPFL_SANTA_CRUZ",
            public_name="CPFL Santa Cruz",
        ),
        Distributor(
            "energisa_sul_sudeste",
            "ESS",
            "07282377000120",
            "Energisa Sul-Sudeste",
            "ENERGISA_SUL-SUDESTE",
            public_name="Energisa Sul-Sudeste",
        ),
    ),
)

REGIONS: dict[str, Region] = {r.code: r for r in (CE, SP)}


def get_region(code: str) -> Region:
    try:
        return REGIONS[code.strip().lower()]
    except KeyError as exc:
        raise KeyError(f"Estado {code!r} sem configuração; há: {', '.join(REGIONS)}.") from exc
