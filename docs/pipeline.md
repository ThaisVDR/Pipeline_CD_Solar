# Pipeline de dados: visão técnica

Este documento descreve o que o pipeline faz, em que ordem, e onde cada resultado é gravado. Para instalar, veja [instalacao.md](instalacao.md). Para a operação do dia a dia, veja [operacao.md](operacao.md).

## Visão geral

O pipeline copia os orçamentos da planilha exportada do CRM da CD Solar, mantida no Google Sheets, para arquivos CSV que o sistema web consome. Não há acesso direto ao banco nem à API do CRM: a fonte é a planilha.

```
Google Sheets ──► Extrair ──► Validar ──[gate]──► Transformar ──► Exportar ──► data/processed/Orçamentos.csv
                    │            │                                    │         data/history/ (snapshot do dia)
                    ▼            ▼                                    ▼         data/processed/status_pipeline.csv
               data/raw/    data/logs/                          (sistema web lê o CSV)
              orcamentos.csv validacao.json
```

O **Apache Airflow 3** orquestra as quatro tarefas. A lógica de negócio fica em `scripts/`, e o arquivo da DAG só chama essas funções.

## Agendamento

A DAG `pipeline_google_sheets` (em `dags/pipeline_google_sheets.py`) roda todos os dias às **06:00**, no fuso `America/Cuiaba`, definido por `schedule="0 6 * * *"` e pelo `start_date` com `tz`.

Configurações da DAG:

| Parâmetro | Valor | Efeito |
|---|---|---|
| `catchup` | `False` | Execuções perdidas enquanto o Airflow estava parado não são recuperadas. |
| `max_active_runs` | `1` | Nunca há duas execuções ao mesmo tempo. |
| `retries` | `2` | Cada tarefa tenta de novo até duas vezes. |
| `retry_delay` | `5 min` | Intervalo entre as tentativas. |

## Tarefas

### 1. Extrair (`scripts/extrair_google_sheets.py`)

- Autentica com a conta de serviço, usando somente o escopo de leitura (`spreadsheets.readonly`).
- Lê a aba de orçamentos. O nome vem da variável `SHEET_ORCAMENTOS` do `.env`; se ela não existir, usa `abas.orcamentos` do `config/config.yaml` (padrão: `Orçamentos`).
- Converte a aba em tabela e descarta linhas sem valor na primeira coluna (o código do orçamento).
- Se a aba ficar vazia depois disso, a tarefa para com erro. Assim, uma planilha vazia não apaga os dados bons.
- Grava a cópia fiel em `data/raw/orcamentos.csv`.

**Atenção:** a gravação em `data/raw/` acontece antes da validação. Se a validação falhar depois, o arquivo cru já terá sido substituído. Quem garante a proteção dos dados que o sistema lê é o `Orçamentos.csv` em `data/processed/`, que só é substituído em uma execução válida.

### 2. Validar (`scripts/validar_dados.py`)

Confere o arquivo cru antes de qualquer transformação. Gera `data/logs/validacao.json` com as contagens, os erros e os avisos.

| Regra | Tipo | Comportamento |
|---|---|---|
| Colunas obrigatórias presentes: `codigo`, `data_criacao`, `valor`, `status` | Erro | Interrompe o pipeline. |
| Aba com pelo menos uma linha de dados | Erro | Interrompe o pipeline. |
| Mais de 20% de valores ilegíveis em `data_criacao` ou `valor` | Erro | Interrompe o pipeline (gate de qualidade). |
| Códigos duplicados | Aviso | Mantém a última ocorrência. |
| Valores vazios ou ilegíveis (até 20%) | Aviso | Registra no log. |
| Status fora de `status_validos` do `config.yaml` | Aviso | Registra no log. |

Se houver erro, a exceção `Validação falhou` aparece no Airflow e nenhuma tarefa seguinte roda. Esse é o **gate de qualidade**: só dado validado segue para a transformação.

### 3. Transformar (`scripts/transformar_dados.py`)

- Converte os nomes das colunas para uma forma interna sem acento e sem espaço (ex.: `Data última modificação` → `data_ultima_modificacao`).
- Remove espaços nas bordas dos valores.
- Remove códigos duplicados, mantendo a última ocorrência.
- Converte datas com o padrão brasileiro (dia primeiro) e grava em formato ISO (`AAAA-MM-DD HH:MM:SS`).
- Converte números no padrão brasileiro para decimal (ex.: `R$ 1.234,56` → `1234.56`). Colunas: `valor`, `potencia`, `tensao`, `frete_valor`, `modulo_quantidade` e `inversor_quantidade`.
- Aplica a allowlist de colunas da LGPD, **somente se** `exportacao.aplicar_allowlist` for `true` no `config.yaml`.
- Devolve os nomes originais das colunas (com acentos e maiúsculas) na saída.
- Registra no log um aviso com os nomes das colunas que podem conter dados pessoais.

### 4. Exportar (`scripts/exportar_dados.py`)

- Grava `data/processed/status_pipeline.csv` com a data e a hora da atualização e o número de linhas.
- Copia `data/processed/Orçamentos.csv` para `data/history/` com a data no nome, por exemplo `Orçamentos_2026-12-04.csv`. Um snapshot por dia.

## Escrita atômica

Todos os arquivos são gravados primeiro em um temporário, com o sufixo `.tmp`, e depois renomeados para o nome final. Assim, quem lê o CSV nunca encontra um arquivo pela metade. A renomeação é a última operação de cada gravação.

## Arquivos gerados

| Caminho | Conteúdo | Quando muda |
|---|---|---|
| `data/raw/orcamentos.csv` | Cópia fiel da aba de orçamentos | A cada extração bem-sucedida |
| `data/logs/validacao.json` | Linhas, erros e avisos da última validação | A cada validação |
| `data/processed/Orçamentos.csv` | Dados tratados, lidos pelo sistema web | Só em execução que passou pela validação |
| `data/processed/status_pipeline.csv` | Hora da última atualização e número de linhas | A cada exportação |
| `data/history/Orçamentos_AAAA-MM-DD.csv` | Snapshot do dia | Uma vez por dia, na exportação |

Os nomes dos arquivos de saída vêm de `arquivos_saida.orcamentos` no `config.yaml`.

## Execução sem Airflow

Para testar a lógica fora do Airflow, na raiz do projeto:

```bash
python -m scripts.executar_pipeline
```

Esse comando roda as quatro etapas em sequência. Ele usa o mesmo `.env` e as mesmas pastas `data/`.

## Testes

A pasta `tests/` tem a estrutura pronta (`test_extracao.py` e `test_validacao.py`), mas os arquivos ainda estão vazios. Rodar `pytest` hoje não valida nada.

## Dependências

- Python 3.12, com a imagem oficial do Airflow (`apache/airflow:3.3.1-python3.12`).
- Bibliotecas do projeto em `requirements.txt`: `gspread`, `google-auth`, `python-dotenv`, `PyYAML` e `pandas`. As versões exatas ainda não estão fixadas.