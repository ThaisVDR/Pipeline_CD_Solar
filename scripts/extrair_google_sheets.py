"""Extração: lê as abas do Sheet de EXTRAÇÃO (alimentado pelo Apps Script) e grava em data/raw/.

Abas lidas:
  - Orcamentos_API  -> data/raw/orcamentos.csv   (obrigatória, não pode vir vazia)
  - Integradores    -> data/raw/integradores.csv (pode vir vazia: o consultor fica em branco)
"""
import os

import pandas as pd

from scripts import utils

log = utils.obter_logger("extracao")


def _para_dataframe(valores) -> pd.DataFrame:
    if not valores:
        return pd.DataFrame()
    largura = max(len(l) for l in valores)
    valores = [list(l) + [""] * (largura - len(l)) for l in valores]
    cab, linhas = valores[0], valores[1:]
    vistos = {}
    unicos = []
    for i, c in enumerate(cab):
        nome = str(c).strip() or f"coluna_{i + 1}"
        vistos[nome] = vistos.get(nome, 0) + 1
        unicos.append(nome if vistos[nome] == 1 else f"{nome}_{vistos[nome]}")
    # Valores crus (UNFORMATTED_VALUE): números chegam como int/float, sem formatação regional.
    linhas = [["" if v is None else str(v) for v in l] for l in linhas]
    return pd.DataFrame(linhas, columns=unicos, dtype=str)


def _ler_aba(planilha, nome: str) -> pd.DataFrame:
    valores = planilha.worksheet(nome).get_all_values(value_render_option="UNFORMATTED_VALUE")
    return _para_dataframe(valores)


def extrair_tudo() -> dict:
    utils.carregar_env()
    cfg = utils.carregar_config()
    sid = os.environ.get("GOOGLE_SHEETS_SPREADSHEET_ID", "").strip()
    if not sid:
        raise RuntimeError("GOOGLE_SHEETS_SPREADSHEET_ID (Sheet de extração) não definido no .env")

    planilha = utils.cliente_sheets().open_by_key(sid)
    abas = {
        "orcamentos": os.environ.get("SHEET_ORCAMENTOS", cfg["abas"]["orcamentos"]),
        "integradores": os.environ.get("SHEET_INTEGRADORES", cfg["abas"]["integradores"]),
    }

    resumo = {}
    for chave, nome in abas.items():
        df = _ler_aba(planilha, nome)
        if chave == "orcamentos":
            if not df.empty:
                df = df[df.iloc[:, 0].str.strip() != ""]  # descarta linhas sem id
            if df.empty:
                raise RuntimeError(f"Aba {nome} veio vazia: abortando para não apagar dados bons.")
        elif df.empty:
            log.warning("Aba %s vazia: o consultor ficará em branco.", nome)
        utils.gravar_csv_atomico(df, utils.RAW_DIR / f"{chave}.csv")
        resumo[chave] = {"linhas": len(df), "colunas": int(df.shape[1])}
        log.info("Aba %s: %s linhas, %s colunas", nome, len(df), df.shape[1])
    return resumo
