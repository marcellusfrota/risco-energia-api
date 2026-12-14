# Cadernos (notebooks)

Dois cadernos que mostram o começo do raciocínio do projeto, da base pública ao modelo. São uma versão didática: seguem o caminho da pesquisa com menos detalhes. Os números oficiais saem do pipeline (`risco`) deste repositório.

| Caderno | O que mostra | Abrir no Colab |
|---|---|---|
| [01_exploracao.ipynb](01_exploracao.ipynb) | A base de interrupções da ANEEL: limpeza, eventos, duração e consumidores afetados, estação chuvosa, causas, junção com a BDGD, ranking de municípios, a chuva da FUNCEME e o El Niño | [abrir](https://colab.research.google.com/github/marcellusfrota/risco-energia-api/blob/main/notebooks/01_exploracao.ipynb) |
| [02_modelo.ipynb](02_modelo.ipynb) | A probabilidade de interrupção relevante por circuito, na semana e no mês: corte dos dados no mês M−2, divisão no tempo, referências simples, LightGBM, calibração e avaliação | [abrir](https://colab.research.google.com/github/marcellusfrota/risco-energia-api/blob/main/notebooks/02_modelo.ipynb) |

Os cadernos estão salvos já executados. Dá para lê-los aqui no GitHub sem rodar nada.

## Rodar no Google Colab

1. No Google Drive, crie a pasta `MyDrive/luzometro/data/`.
2. Ponha nela os arquivos abaixo, soltos ou em subpastas. O caderno procura em todas as subpastas e pelo fim do nome, então prefixos não atrapalham. A estrutura de `data/raw/` do repositório serve como está.

   | Arquivo | Fonte | Tamanho aproximado |
   |---|---|---|
   | `interrupcoes-energia-eletrica-2018.parquet` … `-2026.parquet` (9 arquivos) | ANEEL, [Interrupções de Energia Elétrica nas Redes de Distribuição](https://dadosabertos.aneel.gov.br/dataset/interrupcoes-de-energia-eletrica-nas-redes-de-distribuicao) | 2,3 GB |
   | `*.gdb.zip`, a BDGD da Enel Ceará | ANEEL, Base de Dados Geográfica da Distribuidora | 1,6 GB |
   | `postos*.zip`, a chuva diária dos postos (só no caderno 1) | FUNCEME | 4 MB |
   | `municipios_ce.json`, os nomes dos municípios (só no caderno 1) | IBGE, API de localidades | 80 KB |
   | `roni*.html`, a página do índice do El Niño (só no caderno 1) | CPC/NOAA, [Relative Oceanic Niño Index](https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso/roni/) | 100 KB |

3. Abra o caderno pelo link da tabela de cima e rode as células em ordem. A primeira célula pede acesso ao Drive.

Um arquivo que não estiver na pasta é baixado da fonte oficial na primeira execução. Os endereços da ANEEL vêm do catálogo de dados abertos dela. Baixar tudo leva alguns minutos. Cada caderno usa cerca de 3 GB de memória, o que cabe no Colab gratuito.

## Rodar localmente

Na pasta `api/`, com o [uv](https://docs.astral.sh/uv/):

```
uv sync --group notebooks
```

Abra os cadernos num editor de notebooks (VS Code, JupyterLab) usando o ambiente `.venv` criado pelo uv. Fora do Colab, os cadernos leem `api/data/raw/`, a pasta que o pipeline (`risco download`) preenche.

## Fontes e licenças

- Interrupções da ANEEL: dados abertos, licença Open Data Commons Open Database License (ODbL).
- BDGD (ANEEL), chuva (FUNCEME), municípios (IBGE) e índice RONI (CPC/NOAA): conforme os termos de cada fonte.

Os cadernos não mostram dado pessoal nem coordenada de consumidor. Da BDGD, só leem tabelas sem geometria: a lista de circuitos e a contagem de unidades consumidoras por circuito.

O projeto não tem relação com a distribuidora nem com a ANEEL. Os números são estimativas feitas com dados públicos, não indicadores oficiais nem avisos.
