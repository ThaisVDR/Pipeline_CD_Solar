"""Utilitários compartilhados: caminhos, configuração, logs e escrita segura."""
import json
import logging
import os
import re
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
    """'Data última modificação' -> 'data_ultima_modificacao'."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "_", t.strip().lower()).strip("_")


def gravar_csv_atomico(df, destino: Path) -> None:
    """Grava em temporário e renomeia: o Power BI nunca lê arquivo pela metade."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".tmp")
    df.to_csv(tmp, index=False, encoding="utf-8-sig")
    tmp.replace(destino)


def gravar_json(dados: dict, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(destino)