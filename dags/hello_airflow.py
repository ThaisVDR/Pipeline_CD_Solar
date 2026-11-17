"""DAG de teste de infraestrutura (smoke test).

Não processa dados de negócio. Serve para provar que:
- o Airflow enxerga a DAG;
- a imagem tem Python 3.12, pandas e gspread;
- as pastas do projeto foram montadas dentro do container;
- o Airflow consegue gravar arquivos em data/.
"""
import os
import sys
from pathlib import Path

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="hello_airflow",
    description="Teste de infraestrutura do Airflow",
    schedule=None,  # só roda quando disparada manualmente
    start_date=pendulum.datetime(2026, 1, 1, tz="America/Cuiaba"),
    catchup=False,
    tags=["teste", "infraestrutura"],
)
def hello_airflow():
    @task
    def verificar_ambiente() -> dict:
        import gspread
        import pandas

        data_dir = Path(os.environ.get("DATA_DIR", "/opt/airflow/data"))
        resultado = {
            "python": sys.version.split()[0],
            "pandas": pandas.__version__,
            "gspread": gspread.__version__,
            "pasta_data_existe": data_dir.exists(),
            "pasta_scripts_existe": Path("/opt/airflow/scripts").exists(),
            "config_yaml_existe": Path("/opt/airflow/config/config.yaml").exists(),
            # Só informa SE a variável existe; nunca imprime o valor.
            "id_planilha_definido": bool(os.environ.get("GOOGLE_SHEETS_SPREADSHEET_ID")),
        }
        for chave, valor in resultado.items():
            print(f"{chave}: {valor}")

        if not resultado["pasta_data_existe"]:
            raise RuntimeError("Pasta data/ não foi montada no container.")
        return resultado

    @task
    def escrever_arquivo(info: dict) -> str:
        destino = Path(os.environ.get("DATA_DIR", "/opt/airflow/data")) / "logs" / "hello_airflow.txt"
        destino.parent.mkdir(parents=True, exist_ok=True)

        agora = pendulum.now("America/Cuiaba").isoformat(timespec="seconds")
        linhas = [f"Execucao em {agora}"] + [f"{k}={v}" for k, v in info.items()]

        # Escreve em arquivo temporário e renomeia: evita arquivo pela metade.
        temporario = destino.with_suffix(".tmp")
        temporario.write_text("\n".join(linhas) + "\n", encoding="utf-8")
        temporario.replace(destino)

        print(f"Arquivo gravado em {destino}")
        return str(destino)

    escrever_arquivo(verificar_ambiente())


hello_airflow()