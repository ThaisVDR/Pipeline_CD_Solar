"""Utilitários compartilhados: caminhos, configuração, logs e escrita segura."""
import json
import logging
import os
import re
import shutil
import unicodedata
from pathlib import Path

import yaml

BASE_DIR = Path(__file__).resolve().parents[1]


def _dir_existente(valor, padrao: Path) -> Path:
    """Usa a variável de ambiente só se o caminho existir (evita /opt/airflow no Windows)."""
    if valor and Path(valor).exists():
        return Path(valor)
    return padrao


DATA_DIR = _dir_existente(os.environ.get("DATA_DIR"), BASE_DIR / "data")
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
HISTORY_DIR = DATA_DIR / "history"
LOGS_DIR = DATA_DIR / "logs"


def carregar_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(BASE_DIR / ".env")
    except ImportError:
        pass


def carregar_config() -> dict:
    with open(BASE_DIR / "config" / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def obter_logger(nome: str) -> logging.Logger:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return logging.getLogger(nome)


def normalizar_nome(texto: str) -> str:
    """Uso INTERNO: 'Data última modificação' -> 'data_ultima_modificacao'."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "_", t.strip().lower()).strip("_")


def nome_saida_orcamentos(cfg: dict) -> str:
    """Nome do arquivo tratado. Padrão: 'Orçamentos.csv'."""
    return cfg.get("arquivos_saida", {}).get("orcamentos", "Orçamentos.csv")


def _temporario(destino: Path) -> Path:
    # Soma ".tmp" ao nome inteiro: funciona com ou sem extensão.
    return destino.with_name(destino.name + ".tmp")


def gravar_csv_atomico(df, destino: Path) -> None:
    """Grava em temporário e renomeia: o Power BI nunca lê arquivo pela metade."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = _temporario(destino)
    df.to_csv(tmp, index=False, encoding="utf-8-sig")
    tmp.replace(destino)


def copiar_atomico(origem: Path, destino: Path) -> None:
    """Copia só o conteúdo (sem chmod/utime, que falham na pasta montada do Windows)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = _temporario(destino)
    shutil.copyfile(origem, tmp)
    tmp.replace(destino)


def gravar_json(dados: dict, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = _temporario(destino)
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(destino)

# ===== Google Sheets =====
# Escopo de leitura e escrita: o pipeline lê o Sheet de extração e escreve no Sheet de leitura.
# A conta de serviço deve ser LEITORA no de extração e EDITORA no de leitura.
ESCOPOS_SHEETS = ["https://www.googleapis.com/auth/spreadsheets"]


def caminho_credencial() -> Path:
    candidatos = [
        Path(os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")),
        BASE_DIR / "secrets" / "service_account.json",
    ]
    for c in candidatos:
        if c.is_file():
            return c
    raise FileNotFoundError("Chave não encontrada em secrets/service_account.json")


def cliente_sheets():
    import gspread
    from google.oauth2.service_account import Credentials

    creds = Credentials.from_service_account_file(str(caminho_credencial()), scopes=ESCOPOS_SHEETS)
    return gspread.authorize(creds)
