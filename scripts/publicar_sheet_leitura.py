"""Publicação: escreve o Orçamentos.csv tratado no Sheet de LEITURA, de onde o painel lê.

- Aba de dados (SHEET_LEITURA, padrão "Orçamentos"): reescrita inteira a cada execução.
  Todos os valores vão como TEXTO (valueInputOption=RAW), para o Google não reinterpretar
  datas e números conforme o idioma da planilha.
- Aba "Atualizacao": data/hora da última publicação e número de linhas.

Ordem segura: aumenta a aba se precisar -> grava tudo de uma vez -> só então corta as linhas que sobraram.
Assim o painel nunca encontra a aba vazia.
"""
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from scripts import utils

log = utils.obter_logger("publicacao")
ABA_STATUS = "Atualizacao"


def para_valores(df: pd.DataFrame) -> list:
    """DataFrame -> lista de listas de texto (NaN vira vazio; 6.0 vira '6')."""
    def txt(v):
        if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NA:
            return ""
        if isinstance(v, float):
            return f"{v:.6f}".rstrip("0").rstrip(".")
        return str(v)
    return [list(df.columns)] + [[txt(v) for v in linha] for linha in df.itertuples(index=False)]


def _aba(planilha, nome, linhas, colunas):
    import gspread
    try:
        return planilha.worksheet(nome)
    except gspread.WorksheetNotFound:
        return planilha.add_worksheet(title=nome, rows=max(linhas, 2), cols=max(colunas, 2))


def escrever(ws, valores: list) -> None:
    n_lin, n_col = len(valores), len(valores[0])
    if ws.row_count < n_lin or ws.col_count < n_col:
        ws.resize(rows=max(ws.row_count, n_lin), cols=max(ws.col_count, n_col))
    ws.update(values=valores, range_name="A1", value_input_option="RAW")
    if ws.row_count > n_lin or ws.col_count > n_col:
        ws.resize(rows=n_lin, cols=n_col)


def publicar(resumo=None) -> dict:
    utils.carregar_env()
    cfg = utils.carregar_config()
    sid = os.environ.get("GOOGLE_SHEETS_LEITURA_ID", "").strip()
    if not sid:
        raise RuntimeError("GOOGLE_SHEETS_LEITURA_ID (Sheet de leitura) não definido no .env")
    nome_aba = os.environ.get("SHEET_LEITURA", cfg["abas"].get("leitura", "Orçamentos"))

    origem = utils.PROCESSED_DIR / utils.nome_saida_orcamentos(cfg)
    df = pd.read_csv(origem, dtype=str, keep_default_na=False)
    if df.empty:
        raise RuntimeError("Orçamentos.csv vazio: nada publicado, o Sheet de leitura foi mantido.")

    valores = para_valores(df)
    planilha = utils.cliente_sheets().open_by_key(sid)
    escrever(_aba(planilha, nome_aba, len(valores), len(valores[0])), valores)

    agora = datetime.now(ZoneInfo(os.environ.get("PIPELINE_TIMEZONE", "America/Cuiaba")))
    status = [["ultima_atualizacao", "linhas"], [agora.strftime("%Y-%m-%d %H:%M:%S"), str(len(df))]]
    escrever(_aba(planilha, ABA_STATUS, 2, 2), status)

    log.info("Sheet de leitura, aba %s: %s linhas publicadas.", nome_aba, len(df))
    return {**(resumo or {}), "publicado": len(df)}
