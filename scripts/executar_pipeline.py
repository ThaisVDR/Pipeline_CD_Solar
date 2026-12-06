"""Roda o pipeline inteiro sem Airflow: python -m scripts.executar_pipeline"""
from scripts.extrair_google_sheets import extrair_tudo
from scripts.validar_dados import validar
from scripts.transformar_dados import transformar
from scripts.publicar_sheet_leitura import publicar
from scripts.exportar_dados import exportar

if __name__ == "__main__":
    extrair_tudo()
    validar()
    exportar(publicar(transformar()))
