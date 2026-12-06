"""Transformação: junta orçamentos + consultores e monta a tabela no formato que o painel lê.

Entrada (data/raw/):
  orcamentos.csv    colunas do Apps Script: id, nome, criado_em, atualizado_em, cliente_id, cliente_nome,
                    vendedor_id, vendedor_nome, regiao_*, unidade_id, unidade_nome, status_*, valor, kwp,
                    origem_*, motivo_perda_*, importado_em
  integradores.csv  unidade_id, cnpj, razao_social, nome_fantasia, perfil, cidade, uf, consultor_*, ...

Saída (data/processed/Orçamentos.csv e Sheet de leitura): uma linha por orçamento, SEM dados pessoais
(o cliente vira um hash). Colunas em COLUNAS_SAIDA.
"""
import hashlib
import re

import pandas as pd

from scripts import utils

log = utils.obter_logger("transformacao")

# Ordem e nomes das colunas que o painel lê (formato "painel", o mesmo de public/dados/orcamentos.csv).
COLUNAS_SAIDA = [
    "codigo", "data_criacao", "data_modificacao", "consultor", "status", "valor", "potencia_kwp",
    "fase", "tipo_dimensionamento", "frete_tipo", "frete_valor", "cidade", "cliente_id",
    "integrador", "uf", "regiao", "origem", "motivo_perda",
]

# Unidade da própria distribuidora: nela o vendedor (seller) é o consultor responsável.
UNIDADES_DISTRIBUIDORA = {"1"}


def converter_numero(serie: pd.Series) -> pd.Series:
    """Valores crus da planilha ('23890.5', '6.6', '') -> float. Sem regra de milhar brasileira."""
    return pd.to_numeric(serie.astype(str).str.strip().replace("", pd.NA), errors="coerce")


def converter_data(serie: pd.Series) -> pd.Series:
    """'2026-11-18T10:21:07-03:00' -> Timestamp local (descarta o fuso, que já é o de Brasília/Cuiabá)."""
    s = serie.astype(str).str.strip().str.slice(0, 19).str.replace("T", " ", regex=False)
    return pd.to_datetime(s, format="%Y-%m-%d %H:%M:%S", errors="coerce")


def _id(serie: pd.Series) -> pd.Series:
    """'48211', '48211.0' -> '48211'."""
    return serie.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)


def titulo(v) -> str:
    """'JOÃO DA SILVA' -> 'João Da Silva' (mesma regra do painel)."""
    v = str(v or "").strip()
    if not v:
        return ""
    return re.sub(r"(^|[^\w])(\w)", lambda m: m.group(1) + m.group(2).upper(), v.lower())


def hash_cliente(cliente_id: str, nome: str) -> str:
    chave = f"crm:{cliente_id}" if cliente_id else str(nome or "").strip().upper()
    if not chave:
        return ""
    return hashlib.sha256(f"cdsolar|{chave}".encode("utf-8")).hexdigest()[:10]


def consultor_responsavel(orc: pd.DataFrame) -> pd.Series:
    """Consultor responsável de cada orçamento.

    1. Coluna "consultor" do Sheet de extração (o Apps Script já aplica a regra abaixo), se preenchida.
    2. Senão: unidade da distribuidora -> vendedor; outras -> consultor do integrador;
       integrador sem consultor -> seller (vendedor_nome).
    """
    vazio = pd.Series("", index=orc.index)
    vendedor = orc["vendedor_nome"] if "vendedor_nome" in orc.columns else vazio
    do_integrador = orc["consultor_nome"] if "consultor_nome" in orc.columns else vazio
    distribuidora = orc["unidade_id"].isin(UNIDADES_DISTRIBUIDORA)
    calculado = do_integrador.where(~distribuidora, vendedor)
    calculado = calculado.where(calculado.str.strip() != "", vendedor)
    if "consultor" in orc.columns:
        return orc["consultor"].where(orc["consultor"].str.strip() != "", calculado)
    return calculado


def registros(orc: pd.DataFrame, integ: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por orçamento com TODOS os campos tratados (inclui nome do cliente).

    Usado pela sincronização do Sheet de leitura. NÃO grava em arquivo (tem dado pessoal).
    """
    orc = orc.apply(lambda c: c.astype(str).str.strip()).copy()
    orc["id"] = _id(orc["id"])
    orc["unidade_id"] = _id(orc.get("unidade_id", pd.Series("", index=orc.index)))
    orc = orc.drop_duplicates(subset="id", keep="last")
    cols_integ = ("consultor_nome", "cidade", "uf", "razao_social", "cnpj")
    if integ is not None and not integ.empty and "unidade_id" in integ.columns:
        integ = integ.apply(lambda c: c.astype(str).str.strip()).copy()
        integ["unidade_id"] = _id(integ["unidade_id"])
        integ = integ.drop_duplicates(subset="unidade_id", keep="last")
        cols = ["unidade_id"] + [c for c in cols_integ if c in integ.columns]
        orc = orc.merge(integ[cols], on="unidade_id", how="left", suffixes=("", "_integ"))
    for c in cols_integ:
        if c not in orc.columns:
            orc[c] = ""
    orc[list(cols_integ)] = orc[list(cols_integ)].fillna("")

    def g(col):
        return orc[col] if col in orc.columns else pd.Series("", index=orc.index)

    r = pd.DataFrame({
        "codigo": orc["id"],
        "nome": g("nome"),
        "criado": converter_data(orc["criado_em"]),
        "modificado": converter_data(g("atualizado_em")),
        "consultor": consultor_responsavel(orc).str.strip(),
        "consultor_integrador": orc["consultor_nome"],
        "status": g("status_nome"),
        "valor": converter_numero(orc["valor"]).round(2),
        "kwp": converter_numero(g("kwp")),
        "cliente_nome": g("cliente_nome"),
        "cliente_hash": [hash_cliente(i, n) for i, n in zip(g("cliente_id"), g("cliente_nome"))],
        "integrador": g("unidade_nome"),
        "razao_social": orc["razao_social"],
        "cnpj": orc["cnpj"],
        "cidade": orc["cidade"],
        "uf": orc["uf"].str.upper(),
        "regiao": g("regiao_nome"),
        "origem": g("origem_nome"),
        "motivo_perda": g("motivo_perda_tipo"),
        "vendedor": g("vendedor_nome"),
    })
    return r[r["criado"].notna()].reset_index(drop=True)


def montar(orc: pd.DataFrame, integ: pd.DataFrame) -> pd.DataFrame:
    """Lógica pura (sem arquivos), para facilitar os testes."""
    orc = orc.apply(lambda c: c.astype(str).str.strip()).copy()
    orc["id"] = _id(orc["id"])
    orc["unidade_id"] = _id(orc.get("unidade_id", pd.Series("", index=orc.index)))

    dup = int(orc["id"].duplicated().sum())
    if dup:
        log.warning("%s ids duplicados: mantendo a última ocorrência.", dup)
    orc = orc.drop_duplicates(subset="id", keep="last")

    # Consultor e cidade do integrador, pelo unidade_id (= id do integrador).
    if integ is not None and not integ.empty and "unidade_id" in integ.columns:
        integ = integ.apply(lambda c: c.astype(str).str.strip()).copy()
        integ["unidade_id"] = _id(integ["unidade_id"])
        integ = integ.drop_duplicates(subset="unidade_id", keep="last")
        cols = [c for c in ("unidade_id", "consultor_nome", "cidade", "uf") if c in integ.columns]
        orc = orc.merge(integ[cols], on="unidade_id", how="left", suffixes=("", "_integ"))
    for c in ("consultor_nome", "cidade", "uf"):
        if c not in orc.columns:
            orc[c] = ""
    orc[["consultor_nome", "cidade", "uf"]] = orc[["consultor_nome", "cidade", "uf"]].fillna("")

    consultor = consultor_responsavel(orc)

    criado = converter_data(orc["criado_em"])
    modificado = converter_data(orc.get("atualizado_em", pd.Series("", index=orc.index)))
    valor = converter_numero(orc["valor"]).round(2)
    kwp = converter_numero(orc.get("kwp", pd.Series("", index=orc.index)))

    def g(col):
        return orc[col] if col in orc.columns else pd.Series("", index=orc.index)

    saida = pd.DataFrame({
        "codigo": orc["id"],
        "data_criacao": criado.dt.strftime("%Y-%m-%d"),
        "data_modificacao": modificado.dt.strftime("%Y-%m-%d"),
        "consultor": consultor.map(titulo),
        "status": g("status_nome"),
        "valor": valor,
        "potencia_kwp": kwp,
        # A API não traz estes campos; ficam vazios para o painel continuar lendo o mesmo layout.
        "fase": "", "tipo_dimensionamento": "", "frete_tipo": "", "frete_valor": "",
        "cidade": orc["cidade"].map(titulo),
        "cliente_id": [hash_cliente(i, n) for i, n in zip(g("cliente_id"), g("cliente_nome"))],
        "integrador": g("unidade_nome"),
        "uf": orc["uf"].str.upper(),
        "regiao": g("regiao_nome").map(titulo),
        "origem": g("origem_nome"),
        "motivo_perda": g("motivo_perda_tipo"),
    }, index=orc.index)

    sem_data = saida["data_criacao"].isna()
    if sem_data.any():
        log.warning("%s orçamentos sem data de criação legível foram descartados.", int(sem_data.sum()))
        saida = saida[~sem_data]

    sem_consultor = int((saida["consultor"] == "").sum())
    if sem_consultor:
        log.warning("%s orçamentos sem consultor (integrador ainda não consultado ou sem consultor).",
                    sem_consultor)

    saida = saida.sort_values(["data_criacao", "codigo"], ascending=[False, False])
    return saida[COLUNAS_SAIDA].reset_index(drop=True)


def _ler_raw(nome: str) -> pd.DataFrame:
    caminho = utils.RAW_DIR / nome
    if not caminho.is_file():
        return pd.DataFrame()
    return pd.read_csv(caminho, dtype=str, keep_default_na=False)


def transformar(_validacao=None) -> dict:
    cfg = utils.carregar_config()
    saida = montar(_ler_raw("orcamentos.csv"), _ler_raw("integradores.csv"))
    if saida.empty:
        raise ValueError("Nenhum orçamento válido após a transformação.")

    destino = utils.PROCESSED_DIR / utils.nome_saida_orcamentos(cfg)
    utils.gravar_csv_atomico(saida, destino)
    log.info("%s: %s linhas, %s colunas", destino.name, len(saida), saida.shape[1])
    return {"linhas": len(saida), "colunas": int(saida.shape[1]), "arquivo": destino.name}
