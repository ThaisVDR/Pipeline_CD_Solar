"""Exportação: carimba a atualização e guarda snapshot diário (histórico)."""
import shutil
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from scripts import utils

log = utils.obter_logger("exportacao")


def exportar(resumo=None) -> dict:
    agora = datetime.now(ZoneInfo("America/Cuiaba"))
    status = pd.DataFrame([{
        "ultima_atualizacao": agora.strftime("%Y-%m-%d %H:%M:%S"),
        "linhas_orcamentos": (resumo or {}).get("linhas", 0),
    }])
    utils.gravar_csv_atomico(status, utils.PROCESSED_DIR / "status_pipeline.csv")

    destino = utils.HISTORY_DIR / f"orcamentos_{agora:%Y-%m-%d}.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(utils.PROCESSED_DIR / "orcamentos.csv", destino)
    log.info("Exportado. Snapshot: %s", destino.name)
    return {"snapshot": destino.name}