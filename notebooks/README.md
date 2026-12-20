# Cadernos (notebooks)

Três cadernos que mostram o raciocínio do projeto. Os dois primeiros contam o começo, no Ceará, da base pública ao modelo; o terceiro conta a entrada de São Paulo. São uma versão didática: seguem o caminho da pesquisa com menos detalhes. Os números oficiais saem do pipeline (`risco`) deste repositório.

| Caderno | O que mostra | Abrir no Colab |
|---|---|---|
| [01_exploracao.ipynb](01_exploracao.ipynb) | A base de interrupções da ANEEL: limpeza, eventos, duração e consumidores afetados, estação chuvosa, causas, junção com a BDGD, ranking de municípios, a chuva da FUNCEME e o El Niño | [abrir](https://colab.research.google.com/github/marcellusfrota/risco-energia-api/blob/main/notebooks/01_exploracao.ipynb) |
| [02_modelo.ipynb](02_modelo.ipynb) | A probabilidade de interrupção relevante por circuito, na semana e no mês: corte dos dados no mês M−2, divisão no tempo, referências simples, LightGBM, calibração e avaliação | [abrir](https://colab.research.google.com/github/marcellusfrota/risco-energia-api/blob/main/notebooks/02_modelo.ipynb) |
| [03_sao_paulo.ipynb](03_sao_paulo.ipynb) | A entrada de São Paulo: sete distribuidoras, dois leiautes, a chave do alimentador da Elektro, meses sem dado e quase-duplicados, a junção com a BDGD lida pela rede, os municípios com ficha e os gates | [abrir](https://colab.research.google.com/github/marcellusfrota/risco-energia-api/blob/main/notebooks/03_sao_paulo.ipynb) |

Os cadernos estão salvos já executados. Dá para lê-los aqui no GitHub sem rodar nada.

## Rodar no Google Colab

1. No Google Drive, crie a pasta `MyDrive/luzometro/data/`.
2. Ponha nela os arquivos abaixo, soltos ou em subpastas. O caderno procura em todas as subpastas e pelo fim do nome, então prefixos não atrapalham. A estrutura de `data/raw/` do repositório serve como está.

   | Arquivo | Fonte | Tamanho aproximado |
   |---|---|---|
   | `interrupcoes-energia-eletrica-2018.parquet` … `-2026.parquet` (9 arquivos) | ANEEL, [Interrupções de Energia Elétrica nas Redes de Distribuição](https://dadosabertos.aneel.gov.br/dataset/interrupcoes-de-energia-eletrica-nas-redes-de-distribuicao) | 2,3 GB |
   | `*.gdb.zip`, a BDGD da Enel Ceará (cadernos 1 e 2) | ANEEL, Base de Dados Geográfica da Distribuidora | 1,6 GB |
   | `postos*.zip`, a chuva diária dos postos (só no caderno 1) | FUNCEME | 4 MB |
   | `municipios_ce.json`, os nomes dos municípios (só no caderno 1) | IBGE, API de localidades | 80 KB |
   | `municipios_sp.json`, os nomes dos municípios (só no caderno 3) | IBGE, API de localidades | 280 KB |
   | `malha_municipios_sp_2022.geojson`, o mapa dos municípios (só no caderno 3) | IBGE, API de malhas | 300 KB |
   | `roni*.html`, a página do índice do El Niño (só no caderno 1) | CPC/NOAA, [Relative Oceanic Niño Index](https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso/roni/) | 100 KB |

3. Abra o caderno pelo link da tabela de cima e rode as células em ordem. A primeira célula pede acesso ao Drive.

Um arquivo que não estiver na pasta é baixado da fonte oficial na primeira execução. Os endereços da ANEEL vêm do catálogo de dados abertos dela. Baixar tudo leva alguns minutos. Cada caderno usa cerca de 3 GB de memória, o que cabe no Colab gratuito.

O caderno 3 usa os mesmos arquivos de interrupções e não precisa das BDGDs de São Paulo na pasta: lê pela rede, de dentro de cada `.zip`, só as duas tabelas que usa. Se essa leitura falhar, ele avisa e baixa o arquivo inteiro só daquela distribuidora. Os dois arquivos do IBGE são baixados na primeira execução.

## Rodar localmente

Na pasta `api/`, com o [uv](https://docs.astral.sh/uv/):

```
uv sync --group notebooks
```

Abra os cadernos num editor de notebooks (VS Code, JupyterLab) usando o ambiente `.venv` criado pelo uv. Fora do Colab, os cadernos leem `api/data/raw/`, a pasta que o pipeline (`risco download`) preenche.

## Fontes e licenças

- Interrupções da ANEEL: dados abertos, licença Open Data Commons Open Database License (ODbL).
- BDGD (ANEEL), chuva (FUNCEME), municípios e malha municipal (IBGE) e índice RONI (CPC/NOAA): conforme os termos de cada fonte.

Os cadernos não mostram dado pessoal nem coordenada de consumidor. Da BDGD, só leem tabelas sem geometria: a lista de circuitos, a contagem de unidades consumidoras por circuito e, no caderno 3, os segmentos de rede, só a coluna do circuito.

O projeto não tem relação com as distribuidoras nem com a ANEEL. Os números são estimativas feitas com dados públicos, não indicadores oficiais nem avisos.
