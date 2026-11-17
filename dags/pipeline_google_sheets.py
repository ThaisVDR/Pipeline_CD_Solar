"""DAG real: Google Sheets -> extrair -> validar -> transformar -> exportar.
O Airflow só orquestra; a lógica está em scripts/."""
from datetime import timedelta

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="pipeline_google_sheets",
    description="Atualização diária dos orçamentos para o Power BI",
    schedule="0 6 * * *",  # 06:00, horário de Cuiabá
    start_date=pendulum.datetime(2026, 1, 1, tz="America/Cuiaba"),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["producao", "google-sheets", "power-bi"],
)
def pipeline_google_sheets():
    @task
    def extrair() -> dict:
        from scripts.extrair_google_sheets import extrair_tudo
        return extrair_tudo()

    @task
    def validar(_extracao: dict) -> dict:
        from scripts.validar_dados import validar as v
        return v()

    @task
    def transformar(_validacao: dict) -> dict:
        from scripts.transformar_dados import transformar as t
        return t()

    @task
    def exportar(resumo: dict) -> dict:
        from scripts.exportar_dados import exportar as e
        return e(resumo)

    exportar(transformar(validar(extrair())))


pipeline_google_sheets()