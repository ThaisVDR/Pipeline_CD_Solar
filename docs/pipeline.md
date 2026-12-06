# Pipeline de dados: visão técnica

Este documento descreve o que o pipeline faz, em que ordem, e onde cada resultado é gravado. Para instalar, veja [instalacao.md](instalacao.md). Para a operação do dia a dia, veja [operacao.md](operacao.md).

## Visão geral

A fonte é a API do CRM. Um Apps Script dentro do **Sheet de extração** chama a API e grava as abas `Orcamentos_API` e `Integradores`, de segunda a sábado, às 7h e às 12h. O código do Apps Script fica fora deste repositório, na pasta `AppScript_CRM`.

O pipeline lê o Sheet de extração, trata os dados e sincroniza o **Sheet de leitura**, que é a fonte do painel: atualiza status, valor, cliente e nome dos orçamentos que já existem e insere os novos. Ele também guarda um CSV e um snapshot diário.

```
API do CRM ─► Apps Script ─► Sheet de extração ─► Extrair ─► Validar ─[gate]─► Transformar ─► Publicar ─► Sheet de leitura (painel)
                             (Orcamentos_API,        │          │                 │                       ─► Exportar ─► data/history/
                              Integradores)     data/raw/  data/logs/   data/processed/Orçamentos.csv
```

O **Apache Airflow 3** orquestra as cinco tarefas. A lógica fica em `scripts/`.

## Agendamento

A DAG `pipeline_google_sheets` roda de **segunda a sábado, às 08:15 e às 13:15** (`America/Cuiaba`, cron `15 8,13 * * 1-6`). Esses horários ficam depois das importações do Apps Script das 7h e das 12h. O Google executa cada importação em algum momento dentro da hora marcada.

| Parâmetro | Valor | Efeito |
|---|---|---|
| `catchup` | `False` | Execuções perdidas enquanto o Airflow estava parado não são recuperadas. |
| `max_active_runs` | `1` | Nunca há duas execuções ao mesmo tempo. |
| `retries` | `2` | Cada tarefa tenta de novo até duas vezes. |
| `retry_delay` | `5 min` | Intervalo entre as tentativas. |

## Tarefas

### 1. Extrair (`scripts/extrair_google_sheets.py`)

- Autentica com a conta de serviço. Ela precisa ser **leitora** do Sheet de extração e **editora** do Sheet de leitura.
- Lê as abas `Orcamentos_API` e `Integradores` com valores crus (`UNFORMATTED_VALUE`): os números chegam sem a formatação do idioma.
- Se a aba de orçamentos vier vazia, para com erro. Se a aba de integradores vier vazia, só avisa, e o consultor fica em branco.
- Grava `data/raw/orcamentos.csv` e `data/raw/integradores.csv`.

### 2. Validar (`scripts/validar_dados.py`)

| Regra | Tipo | Comportamento |
|---|---|---|
| Colunas `id`, `criado_em`, `valor`, `status_nome`, `unidade_id` presentes | Erro | Interrompe o pipeline. |
| Pelo menos uma linha | Erro | Interrompe o pipeline. |
| Mais de 20% de `criado_em` ou `valor` ilegíveis | Erro | Interrompe o pipeline. |
| ids duplicados, valores vazios (até 20%), status fora de `status_validos` | Aviso | Registra no log. |

### 3. Transformar (`scripts/transformar_dados.py`)

- Remove ids duplicados e mantém a última ocorrência.
- **Consultor:** usa a coluna `consultor` do Sheet de extração, que o Apps Script já preenche. Se ela vier vazia, aplica a mesma regra: na unidade 1 (a própria distribuidora), o vendedor; nas outras, o consultor do integrador (aba `Integradores`, por `unidade_id`); se o integrador não tiver consultor, o `seller`.
- Converte as datas ISO da API em `AAAA-MM-DD`. Os números chegam com ponto decimal; o valor é arredondado para 2 casas.
- O cliente vira um hash de 10 caracteres (`cliente_id`). Nome, telefone e CPF não saem no CSV.
- Gera as colunas do formato do painel: `codigo, data_criacao, data_modificacao, consultor, status, valor, potencia_kwp, fase, tipo_dimensionamento, frete_tipo, frete_valor, cidade, cliente_id, integrador, uf, regiao, origem, motivo_perda`. A API não traz `fase`, `tipo_dimensionamento` nem frete, então essas colunas ficam vazias.
- Grava `data/processed/Orçamentos.csv` (usado no snapshot diário).

### 4. Publicar (`scripts/publicar_sheet_leitura.py`): sincronização com o Sheet de leitura

A aba `Orçamentos` do Sheet de leitura é a **base** (até 02/12/2026 veio da exportação do CRM, com os responsáveis já tratados). Ela **não é reescrita**. Para cada orçamento da extração, pelo código:

| Situação | O que acontece |
|---|---|
| Já está na leitura, campos iguais | Nada muda |
| Já está na leitura, com status, valor, cliente ou nome diferente | Grava o dado da extração naquela célula e registra no log. **O responsável/consultor e as outras colunas nunca mudam.** |
| Não está na leitura | Insere no topo, com o consultor tratado (passo 3) |
| Está na leitura mas não veio na extração | Nada muda |

- Dado vazio na extração (por exemplo, valor em branco) não apaga o que já está na leitura.
- Cliente e nome são comparados sem diferenciar maiúsculas, acentos e espaços repetidos.
- O layout da aba é reconhecido pelo cabeçalho: **CRM** (`Código`, `Status`, `Valor`, `Cliente`, `Nome`, `Responsável pelo Orçamento`...) ou **painel** (`codigo`, `status`, `valor`, `cliente_id`...). No layout do painel, `cliente_id` só é preenchido quando está vazio, porque o hash da base foi calculado de outro jeito.
- **Log:** cada alteração vira uma linha na aba `Log_Sincronizacao` do Sheet de leitura: `data_hora, codigo, tipo (ATUALIZADO/INSERIDO), campo, valor_anterior, valor_novo`.
- A aba `Atualizacao` recebe a data e a hora, o número de linhas e o resumo da última sincronização.
- Se a aba de leitura não tiver cabeçalho, para com erro (não cria a base do zero).

### 5. Exportar (`scripts/exportar_dados.py`)

- Grava `data/processed/status_pipeline.csv` e o snapshot do dia em `data/history/`.

## Escrita atômica

Todos os arquivos são gravados primeiro em um temporário, com o sufixo `.tmp`, e depois renomeados para o nome final. Assim, quem lê o CSV nunca encontra um arquivo pela metade. A renomeação é a última operação de cada gravação.

## Arquivos gerados

| Caminho | Conteúdo | Quando muda |
|---|---|---|
| `data/raw/orcamentos.csv` | Cópia fiel da aba `Orcamentos_API` | A cada extração bem-sucedida |
| `data/raw/integradores.csv` | Cópia fiel da aba `Integradores` | A cada extração bem-sucedida |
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

Esse comando roda as cinco etapas em sequência. Ele usa o mesmo `.env` e as mesmas pastas `data/`.

## Testes

`pytest` roda os testes de validação e de transformação (`tests/test_validacao.py` e `tests/test_transformacao.py`), sem acessar o Google.

## Dependências

- Python 3.12, com a imagem oficial do Airflow (`apache/airflow:3.3.1-python3.12`).
- Bibliotecas do projeto em `requirements.txt`: `gspread`, `google-auth`, `python-dotenv`, `PyYAML` e `pandas`. As versões exatas ainda não estão fixadas.