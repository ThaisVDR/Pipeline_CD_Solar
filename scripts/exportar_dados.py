"""Exportação: carimba a atualização e guarda snapshot diário (histórico)."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from scripts import utils

log = utils.obter_logger("exportacao")


def exportar(resumo=None) -> dict:
    cfg = utils.carregar_config()
    agora = datetime.now(ZoneInfo("America/Cuiaba"))

    status = pd.DataFrame([{
        "ultima_atualizacao": agora.strftime("%Y-%m-%d %H:%M:%S"),
        "linhas_orcamentos": (resumo or {}).get("linhas", 0),
    }])
    utils.gravar_csv_atomico(status, utils.PROCESSED_DIR / "status_pipeline.csv")

    origem = utils.PROCESSED_DIR / utils.nome_saida_orcamentos(cfg)
    if not origem.is_file():
        raise FileNotFoundError(f"Arquivo tratado não encontrado: {origem.name}")

    # Ex.: 'Orçamentos_2026-11-16' (mantém a extensão, se houver).
    destino = utils.HISTORY_DIR / f"{origem.stem}_{agora:%Y-%m-%d}{origem.suffix}"
    utils.copiar_atomico(origem, destino)
    log.info("Exportado. Snapshot: %s", destino.name)
    return {"snapshot": destino.name}