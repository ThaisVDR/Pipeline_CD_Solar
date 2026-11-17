"""Extração: lê as abas do Google Sheets (somente leitura) e grava em data/raw/."""
import os
from pathlib import Path

import pandas as pd

from scripts import utils

ESCOPOS = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
log = utils.obter_logger("extracao")


def _credencial() -> Path:
    candidatos = [
        Path(os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")),
        utils.BASE_DIR / "secrets" / "service_account.json",
    ]
    for c in candidatos:
        if c.is_file():
            return c
    raise FileNotFoundError("Chave não encontrada em secrets/service_account.json")


def _para_dataframe(valores) -> pd.DataFrame:
    if not valores:
        return pd.DataFrame()
    largura = max(len(l) for l in valores)
    valores = [l + [""] * (largura - len(l)) for l in valores]
    cab, linhas = valores[0], valores[1:]
    vistos = {}
    unicos = []
    for i, c in enumerate(cab):
        nome = c.strip() or f"coluna_{i + 1}"
        vistos[nome] = vistos.get(nome, 0) + 1
        unicos.append(nome if vistos[nome] == 1 else f"{nome}_{vistos[nome]}")
    return pd.DataFrame(linhas, columns=unicos, dtype=str)


def extrair_tudo() -> dict:
    import gspread
    from google.oauth2.service_account import Credentials

    utils.carregar_env()
    cfg = utils.carregar_config()
    sid = os.environ.get("GOOGLE_SHEETS_SPREADSHEET_ID", "").strip()
    if not sid:
        raise RuntimeError("GOOGLE_SHEETS_SPREADSHEET_ID não definido no .env")

    creds = Credentials.from_service_account_file(str(_credencial()), scopes=ESCOPOS)
    planilha = gspread.authorize(creds).open_by_key(sid)

    abas = {
        "orcamentos": os.environ.get("SHEET_ORCAMENTOS", cfg["abas"]["orcamentos"]),
        "status": os.environ.get("SHEET_STATUS", cfg["abas"]["status"]),
        "indices": os.environ.get("SHEET_INDICES", cfg["abas"]["indices"]),
    }
    resumo = {}
    for chave, nome in abas.items():
        df = _para_dataframe(planilha.worksheet(nome).get_all_values())
        if chave == "orcamentos":
            df = df[df.iloc[:, 0].str.strip() != ""]  # descarta linhas sem Código
            if df.empty:
                raise RuntimeError("Aba Orçamentos veio vazia: abortando para não apagar dados bons.")
        utils.gravar_csv_atomico(df, utils.RAW_DIR / f"{chave}.csv")
        resumo[chave] = {"linhas": len(df), "colunas": int(df.shape[1])}
        log.info("Aba %s: %s linhas, %s colunas", chave, len(df), df.shape[1])
    return resumo