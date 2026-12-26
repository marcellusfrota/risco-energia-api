# Luzômetro · pesquisa, pipeline e API

O [Luzômetro](https://luzometro.com.br) estima, com dados públicos, a chance de interrupções **não programadas** de energia no Ceará. Para 168 municípios, ele mostra:

- as horas sem energia por consumidor no ano;
- os meses e as causas mais comuns;
- a probabilidade de uma interrupção relevante na próxima semana e no próximo mês, por município e por circuito.

Este repositório tem a pesquisa, o pipeline de dados e a API que alimenta o site. A interface está em [risco-energia-front](https://github.com/marcellusfrota/risco-energia-front).

**É um projeto independente de pesquisa, não um serviço operacional nem um sistema de alertas, e não tem relação com a Enel nem com a ANEEL.** Os números são estimativas estatísticas, não avisos oficiais.

## O que tem aqui

| Pasta | Conteúdo |
|---|---|
| `src/risco_energia_ce/` | Pesquisa e pipeline, com a linha de comando `risco`. Faz a descoberta das fontes pelo catálogo da ANEEL (CKAN), o download com sha256, a normalização, a junção com a BDGD, o painel circuito-dia, os modelos e os relatórios, além da rotina diária que gera o arquivo de publicação. |
| `packages/luzometro-api/` | API só de leitura (FastAPI) e a linha de comando de administração `luzometro-admin`, que cadastra a vitrine e envia os dados para o S3. |
| `notebooks/` | Dois notebooks didáticos, da base pública ao modelo, que rodam no Google Colab ([como usar](notebooks/README.md)). |
| `scripts/` | Empacotamento da API para a AWS Lambda. |

## Fontes de dados

Todas públicas:

| Fonte | Dado |
|---|---|
| ANEEL | Interrupções nas redes de distribuição (licença ODbL) e BDGD, a Base de Dados Geográfica da Distribuidora |
| FUNCEME | Chuva diária dos postos pluviométricos; vento e temperatura das plataformas de coleta (PCDs) |
| ONS | Curva de carga do subsistema Nordeste |
| CPC/NOAA | Índice RONI, que mede o El Niño |
| IBGE | Nomes e códigos dos municípios |

Os dados brutos ficam em `data/raw/`, fora do Git, e somam uns 4 GB.

## Como o modelo funciona

- **Unidade:** o circuito alimentador, ligado aos municípios e às unidades consumidoras pela BDGD.
- **O que conta como interrupção relevante:** um dia em que interrupções não programadas atingiram, somadas, pelo menos 100 consumidores do circuito. A semana ou o mês é positivo se algum dia dele foi.
- **Sem vazamento de dados:** a ANEEL publica com atraso, então as variáveis usam só dados até o fim do mês M−2. É o que estaria disponível no dia da previsão.
- **Modelo:** LightGBM, com a probabilidade que ele devolve, sem calibração posterior. A calibração por faixas é usada só em referências de comparação. A configuração foi congelada antes do holdout (julho a setembro de 2026), que foi avaliado uma única vez.

Resultados no holdout, comparados com a prevalência:

| Horizonte | Brier skill score | ROC-AUC | Erro de calibração (ECE) |
|---|---|---|---|
| Próxima semana | 0,216 | 0,769 | 0,016 |
| Próximo mês | 0,383 | 0,862 | 0,036 |

O que ficou de fora:
- **Previsão para o dia seguinte:** o modelo diário empata com uma referência sazonal, então essa previsão não entrou no produto.
- **El Niño:** entra só como contexto descritivo e como cenários da quadra chuvosa, e não como variável do modelo.

## API

- **Rotas:** `GET /v1/health`, `/v1/meta`, `/v1/state`, `/v1/municipalities`, `/v1/municipalities/{code}` (código IBGE), `/v1/showcase` e `/v1/showcase/photos/{name}`.
- **Clean Architecture:** domínio, casos de uso, adaptadores e apresentação, com a regra de dependência verificada por teste.
- **Respostas:** JSON em camelCase, `ETag` com `304`, `Cache-Control` curto, CORS só para as origens configuradas e erros num formato único.
- **Vitrine:** os produtos da aba Produtos ficam num banco SQLite, com SQLAlchemy Core e migrações Alembic. O cadastro é pela linha de comando (`luzometro-admin`). A vitrine nunca influencia dados, métodos nem textos de risco.
- **Produção:** AWS Lambda (Python 3.13, arm64) atrás do CloudFront, lendo o arquivo de publicação e uma cópia do banco num bucket S3. A infraestrutura é descrita em Terraform, num repositório separado.

## Uso local

Requer Python 3.12 ou mais novo e o [uv](https://docs.astral.sh/uv/).

```
uv sync --all-packages
uv run pytest
uv run risco --help
uv run --package luzometro-api uvicorn luzometro_api.main:app --reload --port 8000
```

A configuração da API (prefixo `LUZOMETRO_`) está descrita em `packages/luzometro-api/.env.example`.

Comandos principais do pipeline:

```
uv run risco discover-sources      # manifesto das fontes pelo catálogo da ANEEL (sem baixar)
uv run risco download              # baixa os recursos selecionados, com sha256
uv run risco extract-interruptions # registros da Enel Ceará, sem duplicatas exatas
uv run risco build-events          # trechos, eventos e contagens
uv run risco match-bdgd            # junção com a BDGD e métricas de cobertura
uv run risco build-panel           # painel circuito-dia com rótulos e variáveis
uv run risco benchmark-horizons    # referências e modelos na semana e no mês
uv run risco enso-context          # El Niño, chuva e interrupções na quadra chuvosa
uv run risco season-outlook        # cenários da quadra chuvosa
uv run risco update                # rotina diária: catálogo da ANEEL, versões novas e arquivo de publicação
```

No site, a rotina roda todo dia no GitHub Actions, com o código da `main` deste repositório. Ela só publica quando começa uma semana ou um mês novo, ou quando a ANEEL divulga um arquivo novo. Antes de publicar, confere se o resultado pode substituir o que está no ar (`risco product check-release`).

## Qualidade

- Testes com pytest e fixtures sintéticas pequenas. Dados sintéticos testam o código, nunca a viabilidade.
- Lint e formatação com Ruff, e tipagem com mypy em modo estrito.
- Contagens registradas em cada etapa do pipeline: lidas, mantidas, descartadas e com correspondência.

## Licença

O código está sob a licença MIT com a condição Commons Clause: pode ser usado, copiado e modificado, mas não vendido (ver [LICENSE](LICENSE)). Os dados das fontes e os derivados deles seguem as licenças de cada fonte. Os de interrupções da ANEEL, por exemplo, estão sob a ODbL.
