"""Validação: confere o cru ANTES de transformar. Erros críticos interrompem o pipeline."""
import pandas as pd

from scripts import utils
from scripts.transformar_dados import converter_data, converter_numero

log = utils.obter_logger("validacao")
OBRIGATORIAS = ["codigo", "data_criacao", "valor", "status"]


def validar() -> dict:
    cfg = utils.carregar_config()
    df = pd.read_csv(utils.RAW_DIR / "orcamentos.csv", dtype=str, keep_default_na=False)
    df.columns = [utils.normalizar_nome(c) for c in df.columns]

    erros, avisos = [], []
    faltando = [c for c in OBRIGATORIAS if c not in df.columns]
    if faltando:
        erros.append(f"Colunas obrigatórias ausentes: {faltando} (a planilha mudou?)")
    if len(df) == 0:
        erros.append("Nenhuma linha de dados.")

    if not erros:
        dup = int(df["codigo"].duplicated().sum())
        if dup:
            avisos.append(f"{dup} códigos duplicados (a última ocorrência será mantida).")
        for nome, serie in (("data_criacao", converter_data(df["data_criacao"])),
                            ("valor", converter_numero(df["valor"]))):
            qtd = int(serie.isna().sum())
            pct = qtd / len(df)
            if pct > 0.20:
                erros.append(f"{nome}: {pct:.0%} dos valores ilegíveis (formato mudou?)")
            elif qtd:
                avisos.append(f"{nome}: {qtd} valores vazios/ilegíveis ({pct:.1%})")
        validos = set(cfg.get("status_validos", []))
        desconhecidos = sorted(set(df["status"].str.strip()) - validos - {""})
        if validos and desconhecidos:
            avisos.append(f"Status não previstos: {desconhecidos}")

    relatorio = {"linhas": len(df), "erros": erros, "avisos": avisos}
    utils.gravar_json(relatorio, utils.LOGS_DIR / "validacao.json")
    for a in avisos:
        log.warning(a)
    if erros:
        raise ValueError("Validação falhou: " + " | ".join(erros))
    log.info("Validação OK: %s linhas, %s avisos", len(df), len(avisos))
    return relatorio