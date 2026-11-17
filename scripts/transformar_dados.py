"""Transformação: limpa, padroniza tipos e exporta TODAS as colunas com os nomes originais."""
import re

import pandas as pd

from scripts import utils

log = utils.obter_logger("transformacao")

# Só para AVISAR no log (mostra nomes de colunas, nunca valores).
PADRAO_PESSOAL = re.compile(r"cpf|cnpj|telefone|fone|cliente")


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

    # Guarda os nomes originais (ex.: 'Código') para devolvê-los na saída.
    nomes_originais = {utils.normalizar_nome(c): c for c in df.columns}
    if len(nomes_originais) != len(df.columns):
        raise ValueError(
            "Duas colunas da planilha têm o mesmo nome após normalizar. "
            "Renomeie uma delas na planilha."
        )
    df.columns = [utils.normalizar_nome(c) for c in df.columns]
    df = df.apply(lambda c: c.str.strip())

    df = df.drop_duplicates(subset="codigo", keep="last")

    for col in ("data_criacao", "data_ultima_modificacao"):
        if col in df.columns:
            df[col] = converter_data(df[col])
    for col in ("valor", "potencia", "tensao", "frete_valor",
                "modulo_quantidade", "inversor_quantidade"):
        if col in df.columns:
            df[col] = converter_numero(df[col])

    if cfg.get("exportacao", {}).get("aplicar_allowlist", False):
        # Modo restrito: só sai o que está em colunas_autorizadas.
        autorizadas = [utils.normalizar_nome(c) for c in cfg["colunas_autorizadas"]["orcamentos"]]
        existentes = [c for c in autorizadas if c in df.columns]
        ausentes = [c for c in autorizadas if c not in df.columns]
        if ausentes:
            log.warning("Colunas autorizadas que não existem na planilha: %s", ausentes)
        if not existentes:
            raise ValueError("Allowlist vazia ou sem correspondência: nada a exportar.")
        saida = df[existentes].copy()
    else:
        # Modo atual: exporta todas as colunas.
        saida = df.copy()
        pessoais = [nomes_originais[c] for c in saida.columns if PADRAO_PESSOAL.search(c)]
        if pessoais:
            log.warning("Exportando colunas com possíveis dados pessoais: %s", pessoais)

    # Datas em ISO: sem ambiguidade de região no Power BI.
    for col in saida.columns:
        if pd.api.types.is_datetime64_any_dtype(saida[col]):
            saida[col] = saida[col].dt.strftime("%Y-%m-%d %H:%M:%S")

    # Devolve os nomes originais das colunas (maiúsculas e acentos da planilha).
    saida.columns = [nomes_originais.get(c, c) for c in saida.columns]

    destino = utils.PROCESSED_DIR / utils.nome_saida_orcamentos(cfg)
    utils.gravar_csv_atomico(saida, destino)
    log.info("%s: %s linhas, %s colunas", destino.name, len(saida), saida.shape[1])
    return {"linhas": len(saida), "colunas": int(saida.shape[1]), "arquivo": destino.name}