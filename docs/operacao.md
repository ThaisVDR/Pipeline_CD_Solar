# Operação

Este guia é para quem mantém o pipeline no dia a dia: acompanhar as execuções, conferir os resultados e fazer ajustes de configuração. Para instalar o ambiente, veja [instalacao.md](instalacao.md). Para resolver falhas, veja [solucao_problemas.md](solucao_problemas.md).

## Rotina diária

O pipeline roda sozinho às **06:00** (horário de Cuiabá). Uma rotina de conferência leva poucos minutos:

1. Abra <http://localhost:8080> e entre na interface do Airflow.
2. Em **DAGs**, procure `pipeline_google_sheets`. A bolinha de status deve estar verde para a execução do dia.
3. Confira o arquivo `data/processed/status_pipeline.csv`. A data e a hora da última atualização devem ser do dia.
4. Se houver falha, a DAG fica vermelha. Veja a seção de [Acompanhar uma falha](#acompanhar-uma-falha).

## Onde conferir o resultado

| Arquivo | Para que serve |
|---|---|
| `data/processed/status_pipeline.csv` | Confirma que a última atualização aconteceu e quantas linhas foram exportadas. |
| `data/logs/validacao.json` | Mostra os erros e os avisos da última validação. Avisos não param o pipeline; erros param. |
| `data/processed/Orçamentos.csv` | Arquivo que o sistema web lê. |
| `data/history/Orçamentos_AAAA-MM-DD.csv` | Snapshot do dia, para auditar a evolução dos orçamentos. |
| `data/raw/orcamentos.csv` | Cópia fiel da planilha na última extração. |

Os arquivos em `data/` podem conter dados pessoais. Não os envie por e-mail nem por canais públicos.

## Executar manualmente

Para rodar fora do horário, na interface do Airflow:

1. Abra a DAG `pipeline_google_sheets`.
2. Clique em **Trigger** (ícone de play).

A DAG tem `max_active_runs = 1`, então, se já houver uma execução em andamento, a nova espera na fila.

## Acompanhar uma execução

Cada tarefa tem seu log na interface do Airflow. Clique na tarefa e depois em **Logs**. Os logs mostram, em ordem:

- `Aba orcamentos: N linhas, M colunas`, quando a extração termina.
- `Validação OK` ou a mensagem de erro, na validação.
- Avisos de colunas que podem conter dados pessoais, na transformação.
- `Exportado. Snapshot: ...`, na exportação.

## Pausar e retomar

Para suspender as execuções automáticas, use o botão de pausa ao lado do nome da DAG. Para retomar, ative o botão de novo. Uma DAG pausada não roda nem no horário agendado nem por gatilho manual.

## Ajustar a configuração

O arquivo `config/config.yaml` controla o comportamento sem alterar o código. Ele é lido a cada execução, então não é preciso reconstruir a imagem.

| Chave | Efeito |
|---|---|
| `abas.orcamentos` | Nome da aba, se `SHEET_ORCAMENTOS` não estiver no `.env`. |
| `arquivos_saida.orcamentos` | Nome do CSV tratado. Padrão: `Orçamentos.csv`. |
| `exportacao.aplicar_allowlist` | `true` exporta só as colunas de `colunas_autorizadas`. `false` exporta todas. |
| `status_validos` | Lista de status esperados. Status fora dela geram aviso. |
| `colunas_autorizadas.orcamentos` | Colunas que saem quando a allowlist está ativa. |

**Atenção sobre a allowlist:** hoje `aplicar_allowlist` está em `false`, então o `Orçamentos.csv` contém todas as colunas, inclusive dados pessoais de clientes. Veja [seguranca.md](seguranca.md) antes de mudar essa configuração.

O `.env` tem o nome das abas e o ID da planilha. Alterações nele exigem reiniciar os containers: `docker compose up -d`.

## Alterações no código

As pastas `scripts/`, `dags/` e `config/` são montadas nos containers, então mudanças nelas valem na próxima execução. Dependências novas (alterações em `requirements.txt` ou no `Dockerfile`) exigem reconstruir a imagem:

```bash
docker build -t pipeline-airflow:1.0 .
docker compose up -d
```

Antes de subir mudanças, rode os testes localmente. A pasta `tests/` ainda não tem testes implementados.

## Acompanhar uma falha

1. Abra a execução vermelha na DAG e identifique a tarefa que falhou: `extrair`, `validar`, `transformar` ou `exportar`.
2. Leia o log da tarefa. A última linha de erro costuma dizer o motivo.
3. Compare com a tabela de [solucao_problemas.md](solucao_problemas.md).

Enquanto a extração ou a validação falharem, o `Orçamentos.csv` do último dia válido continua disponível para o sistema web. As tarefas são repetidas duas vezes antes de a execução ser marcada como falha definitiva.

## Limpeza de dados antigos

A pasta `data/history/` cresce um arquivo por dia e não é apagada pelo pipeline. Se o espaço virar problema, mova os arquivos mais antigos para outro local, de preferência com acesso restrito, sem apagá-los sem registro.