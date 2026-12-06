# Instalação

Este guia leva o projeto do zero até uma execução do pipeline pelo Airflow, rodando em Docker. Para entender o que o pipeline faz, veja [pipeline.md](pipeline.md).

## Pré-requisitos

- **Docker Desktop** (Windows ou macOS) ou Docker Engine com o plugin Compose (Linux).
- Recursos mínimos recomendados pelo próprio Airflow: **4 GB de memória** para o Docker, **2 CPUs** e **10 GB de disco livre**.
- Acesso ao repositório `ThaisVDR/Pipeline_CD_Solar`.
- A **chave da conta de serviço** do Google (arquivo JSON), fornecida pela empresa.
- Acesso à planilha do Google Sheets com os orçamentos, compartilhada com o e-mail da conta de serviço.

## 1. Clonar o repositório

```bash
git clone https://github.com/ThaisVDR/Pipeline_CD_Solar.git
cd Pipeline_CD_Solar
```

## 2. Criar o arquivo `.env`

Copie o modelo e preencha os valores:

```bash
cp .env.example .env
```

No Windows, use `copy .env.example .env` no Prompt de Comando.

Variáveis que você precisa conferir:

| Variável | O que colocar |
|---|---|
| `AIRFLOW_UID` | `50000` no Windows e no macOS. No Linux, o valor de `id -u`. |
| `GOOGLE_SHEETS_SPREADSHEET_ID` | O trecho da URL da planilha entre `/d/` e `/edit`. |
| `GOOGLE_APPLICATION_CREDENTIALS` | `/opt/airflow/secrets/service_account.json` (não altere). |
| `SHEET_ORCAMENTOS` | Nome exato da aba de orçamentos. Padrão: `Orçamentos`. |
| `FERNET_KEY` | Chave Fernet própria. Veja a nota abaixo. |

**Nota sobre `FERNET_KEY`:** o `.env.example` do repositório já traz um valor de exemplo. Não use esse valor em produção: gere uma chave nova, por exemplo com `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`, e troque no `.env`.

O arquivo `.env` contém segredos e está no `.gitignore`. Não o envie para o Git.

## 3. Colocar a chave da conta de serviço

Salve o arquivo JSON da conta de serviço como:

```
secrets/service_account.json
```

A pasta `secrets/` também está no `.gitignore`. Dentro dos containers, ela é montada somente para leitura.

## 4. Compartilhar a planilha

Abra a planilha no Google Sheets, clique em **Compartilhar** e adicione o e-mail da conta de serviço (campo `client_email` do JSON) com permissão de **Leitor**. Sem isso, a extração falha com erro de permissão.

## 5. Construir a imagem

O `docker-compose.override.yaml` usa uma imagem chamada `pipeline-airflow:1.0`, que não vem pronta. Construa-a a partir do `Dockerfile`:

```bash
docker build -t pipeline-airflow:1.0 .
```

O build baixa o arquivo de constraints do Airflow pelo GitHub, então precisa de acesso à internet.

## 6. Inicializar o banco do Airflow

```bash
docker compose up airflow-init
```

Espere terminar. A mensagem final deve indicar que o processo foi concluído, e o container `airflow-init` deve sair com código 0. Esse passo cria o banco e o usuário administrador.

## 7. Subir os serviços

```bash
docker compose up -d
```

O Compose lê automaticamente o `docker-compose.override.yaml`, que troca a imagem por `pipeline-airflow:1.0` e monta as pastas `scripts/`, `data/` e `secrets/` nos containers.

O Airflow roda em **modo simples** (`LocalExecutor`), pensado para um notebook: só sobem `postgres`, `airflow-apiserver`, `airflow-scheduler` (que também executa as tarefas) e `airflow-dag-processor`. Não há Redis, worker Celery, triggerer nem Flower. O `airflow-init` roda uma vez e encerra.

Vindo da versão antiga (com Celery), derrube os containers que sobraram antes de subir:

```bash
docker compose down --remove-orphans
docker compose up -d
```

Confira se tudo está saudável:

```bash
docker compose ps
```

## 8. Acessar a interface

Abra <http://localhost:8080> e entre com:

- Usuário: `airflow`
- Senha: `airflow`

Esses são os valores padrão do `docker-compose.yaml`. Troque-os antes de usar o ambiente com dados reais (veja [seguranca.md](seguranca.md)).

## 9. Ativar e testar a DAG

1. Na lista de DAGs, procure `hello_airflow`. Ative-a e dispare uma execução manual. Ela testa o ambiente sem tocar nos dados de negócio.
2. Procure `pipeline_google_sheets`. Ative-a e dispare uma execução manual, para não esperar as 06:00.
3. Quando as quatro tarefas ficarem verdes, confira os arquivos em `data/processed/` e `data/history/`.

As DAGs começam pausadas por padrão (`DAGS_ARE_PAUSED_AT_CREATION`), então é preciso ativá-las uma vez.

## Executar sem Docker (opcional)

Para testar a lógica localmente, com Python 3.12:

```bash
python -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m scripts.executar_pipeline
```

Esse modo não usa o Airflow, então não há agendamento nem novas tentativas. As pastas `data/` são as mesmas do projeto.

## Parar o ambiente

```bash
docker compose down
```

Os dados do Postgres ficam no volume `postgres-db-volume`. Para apagar tudo, inclusive o histórico do Airflow, use `docker compose down -v`. Isso não apaga as pastas `data/`, que estão no seu disco.