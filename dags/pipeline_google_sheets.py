"""DAG: Sheet de extração (Apps Script/API do CRM) -> extrair -> validar -> transformar
-> publicar no Sheet de leitura (painel) -> exportar snapshot.
O Airflow só orquestra; a lógica está em scripts/."""
from datetime import timedelta

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="pipeline_google_sheets",
    description="Orçamentos do CRM: Sheet de extração -> Sheet de leitura do painel",
    # Seg a sáb, 08:15 e 13:15 (Cuiabá): depois das importações do Apps Script das 7h e 12h,
    # que o Google executa em algum momento dentro da hora marcada.
    schedule="15 8,13 * * 1-6",
    start_date=pendulum.datetime(2026, 1, 1, tz="America/Cuiaba"),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["producao", "google-sheets", "painel"],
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
    def publicar(resumo: dict) -> dict:
        from scripts.publicar_sheet_leitura import publicar as p
        return p(resumo)

    @task
    def exportar(resumo: dict) -> dict:
        from scripts.exportar_dados import exportar as e
        return e(resumo)

    exportar(publicar(transformar(validar(extrair()))))


pipeline_google_sheets()
