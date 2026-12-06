"""Validação: confere o cru ANTES de transformar. Erros críticos interrompem o pipeline."""
import pandas as pd

from scripts import utils
from scripts.transformar_dados import converter_data, converter_numero

log = utils.obter_logger("validacao")
OBRIGATORIAS = ["id", "criado_em", "valor", "status_nome", "unidade_id"]


def checar(df: pd.DataFrame, status_validos=None) -> dict:
    """Lógica pura: devolve {'erros': [...], 'avisos': [...]}."""
    erros, avisos = [], []
    faltando = [c for c in OBRIGATORIAS if c not in df.columns]
    if faltando:
        erros.append(f"Colunas obrigatórias ausentes: {faltando} (o Apps Script mudou?)")
    if len(df) == 0:
        erros.append("Nenhuma linha de dados.")

    if not erros:
        dup = int(df["id"].duplicated().sum())
        if dup:
            avisos.append(f"{dup} ids duplicados (a última ocorrência será mantida).")
        for nome, serie in (("criado_em", converter_data(df["criado_em"])),
                            ("valor", converter_numero(df["valor"]))):
            qtd = int(serie.isna().sum())
            pct = qtd / len(df)
            if pct > 0.20:
                erros.append(f"{nome}: {pct:.0%} dos valores ilegíveis (formato mudou?)")
            elif qtd:
                avisos.append(f"{nome}: {qtd} valores vazios/ilegíveis ({pct:.1%})")
        validos = set(status_validos or [])
        desconhecidos = sorted(set(df["status_nome"].str.strip()) - validos - {""})
        if validos and desconhecidos:
            avisos.append(f"Status não previstos: {desconhecidos}")
    return {"erros": erros, "avisos": avisos}


def validar(_extracao=None) -> dict:
    cfg = utils.carregar_config()
    df = pd.read_csv(utils.RAW_DIR / "orcamentos.csv", dtype=str, keep_default_na=False)
    res = checar(df, cfg.get("status_validos", []))

    integ = utils.RAW_DIR / "integradores.csv"
    if not integ.is_file() or integ.stat().st_size < 10:
        res["avisos"].append("Aba Integradores vazia: o consultor ficará em branco.")

    relatorio = {"linhas": len(df), **res}
    utils.gravar_json(relatorio, utils.LOGS_DIR / "validacao.json")
    for a in res["avisos"]:
        log.warning(a)
    if res["erros"]:
        raise ValueError("Validação falhou: " + " | ".join(res["erros"]))
    log.info("Validação OK: %s linhas, %s avisos", len(df), len(res["avisos"]))
    return relatorio
