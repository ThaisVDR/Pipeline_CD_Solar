# A versão do Airflow DEVE ser a mesma do docker-compose.yaml oficial (Fase 7).
ARG AIRFLOW_VERSION=3.3.1
FROM apache/airflow:${AIRFLOW_VERSION}-python3.12

# Repetimos o ARG após o FROM para poder usá-lo abaixo.
ARG AIRFLOW_VERSION=3.3.1

COPY requirements.txt /requirements.txt

# Instala as dependências do projeto respeitando o arquivo oficial de
# "constraints" do Airflow, para não quebrar bibliotecas internas dele.
# Importante: este comando roda como usuário "airflow" (não use root).
RUN pip install --no-cache-dir -r /requirements.txt \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-3.12.txt"