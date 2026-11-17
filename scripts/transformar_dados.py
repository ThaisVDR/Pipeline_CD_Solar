"""Transformação: limpa, padroniza tipos e aplica a allowlist de colunas (LGPD)."""
import re

import pandas as pd

from scripts import utils

log = utils.obter_logger("transformacao")


def converter_numero(serie: pd.Series) -> pd.Series:
    """'R$ 1.234,56' -> 1234.56 ; '1234.5' -> 1234.5 ; '' -> NaN."""
    def conv(v):
        s = str(v).replace("R$", "").replace("%", "").replace("\xa0", "").strip()
        if not s:
            return float("nan")
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
            s = s.replace(".", "")
        try:
            return float(s)
        except ValueError:
            return float("nan")
    return serie.map(conv)


def converter_data(serie: pd.Series) -> pd.Series:
    s = serie.astype(str).str.strip().replace("", pd.NA)
    return pd.to_datetime(s, dayfirst=True, errors="coerce", format="mixed")


def transformar() -> dict:
    cfg = utils.carregar_config()
    df = pd.read_csv(utils.RAW_DIR / "orcamentos.csv", dtype=str, keep_default_na=False)
    df.columns = [utils.normalizar_nome(c) for c in df.columns]
    df = df.apply(lambda c: c.str.strip())

    df = df.drop_duplicates(subset="codigo", keep="last")

    for col in ("data_criacao", "data_ultima_modificacao"):
        if col in df.columns:
            df[col] = converter_data(df[col])
    for col in ("valor", "potencia", "tensao", "frete_valor", "modulo_quantidade", "inversor_quantidade"):
        if col in df.columns:
            df[col] = converter_numero(df[col])

    # Allowlist: só sai o que está autorizado. Lista vazia = nada sai (padrão seguro).
    autorizadas = [utils.normalizar_nome(c) for c in cfg["colunas_autorizadas"]["orcamentos"]]
    existentes = [c for c in autorizadas if c in df.columns]
    ausentes = [c for c in autorizadas if c not in df.columns]
    if ausentes:
        log.warning("Colunas autorizadas que não existem na planilha: %s", ausentes)
    if not existentes:
        raise ValueError("Allowlist vazia ou sem correspondência: nada a exportar.")
    saida = df[existentes].copy()

    # Datas em ISO: sem ambiguidade de região no Power BI.
    for col in saida.columns:
        if pd.api.types.is_datetime64_any_dtype(saida[col]):
            saida[col] = saida[col].dt.strftime("%Y-%m-%d %H:%M:%S")

    utils.gravar_csv_atomico(saida, utils.PROCESSED_DIR / "orcamentos.csv")
    log.info("orcamentos.csv: %s linhas, %s colunas", len(saida), saida.shape[1])
    return {"linhas": len(saida), "colunas": int(saida.shape[1])}