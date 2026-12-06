"""Publicação: sincroniza os orçamentos da extração com a aba de dados do Sheet de LEITURA.

A aba de leitura é a BASE (até 02/12/2026 veio da exportação do CRM, com os responsáveis já tratados)
e NUNCA é reescrita inteira. Para cada orçamento da extração, pelo código:

  - Já está na leitura: compara status, valor, cliente e nome. Iguais: nada muda. Diferentes: grava o
    valor da extração e registra cada campo alterado na aba "Log_Sincronizacao".
    O consultor/responsável e as outras colunas NUNCA são alterados.
  - Não está na leitura: insere no topo, com o consultor responsável já tratado (ver
    transformar_dados.consultor_responsavel) e registra "INSERIDO" no log.
  - Está na leitura mas não veio na extração: fica como está.

Funciona com os dois layouts de aba, reconhecidos pelo cabeçalho da linha 1:
  - "crm":    exportação do CRM (Código, Nome, Data criação, Status, Valor, Cliente, Responsável pelo Orçamento...)
  - "painel": formato do painel (codigo, data_criacao, consultor, status, valor, cliente_id...)

A aba "Atualizacao" recebe data/hora e o resumo da última sincronização.
"""
import os
import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from scripts import utils

log = utils.obter_logger("publicacao")
ABA_STATUS = "Atualizacao"
ABA_LOG = "Log_Sincronizacao"
CAB_LOG = ["data_hora", "codigo", "tipo", "campo", "valor_anterior", "valor_novo"]
# LGPD: colunas com dado pessoal que NÃO podem ficar no Sheet de leitura (compartilhado por link).
# Se aparecerem (por exemplo, numa nova carga da base), são apagadas antes da sincronização.
COLUNAS_PROIBIDAS = ["Cliente telefone", "Cliente CPF/CNPJ"]


# ---------------------------------------------------------------- utilidades
def normaliza(s) -> str:
    t = unicodedata.normalize("NFD", str(s if s is not None else ""))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip().lower()


def codigo(v) -> str:
    """11699, 11699.0, '11699', '11699.0' -> '11699'."""
    if v is None:
        return ""
    s = str(v).strip()
    if not s:
        return ""
    try:
        return str(int(round(float(s))))
    except ValueError:
        return s


def numero(v):
    """Número da planilha ou texto ('34427.12', '34.427,12', 'R$ 1.234,50') -> float com 2 casas, ou None."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = re.sub(r"[R$\s]", "", str(v))
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def txt_num(n) -> str:
    return "" if n is None else f"{n:.2f}".rstrip("0").rstrip(".")


def texto(v) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def _num_ou_none(v):
    return None if v is None or pd.isna(v) else float(v)


def para_valores(df: pd.DataFrame) -> list:
    """DataFrame -> lista de listas de texto (NaN vira vazio; 6.0 vira '6')."""
    def txt(v):
        if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NA:
            return ""
        if isinstance(v, float):
            return f"{v:.6f}".rstrip("0").rstrip(".")
        return str(v)
    return [list(df.columns)] + [[txt(v) for v in linha] for linha in df.itertuples(index=False)]


def _sem_formula(v):
    """Em USER_ENTERED, texto que começa com = + - @ viraria fórmula: força texto."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


def _titulo(v) -> str:
    from scripts.transformar_dados import titulo
    return titulo(v)


def _dt(ts, fmt):
    return "" if ts is None or pd.isna(ts) else ts.strftime(fmt)


def _kwp_txt(v):
    return "" if v is None or pd.isna(v) else f"{float(v):.6f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- layouts
# Para cada layout: colunas aceitas por campo, campos atualizáveis e como montar uma linha nova.
LAYOUTS = {
    "crm": {
        "codigo": ["Código"],
        "atualizaveis": {  # campo no log -> (colunas aceitas, comparação, valor da extração)
            "Status": (["Status"], "exato", lambda r: texto(r["status"])),
            "Valor": (["Valor"], "numero", lambda r: r["valor"]),
            "Cliente": (["Cliente"], "texto", lambda r: texto(r["cliente_nome"]).upper()),
            "Nome": (["Nome"], "texto", lambda r: texto(r["nome"])),
        },
        "nova": {
            "Código": lambda r: int(r["codigo"]) if r["codigo"].isdigit() else r["codigo"],
            "Nome": lambda r: texto(r["nome"]),
            # ISO: o Google reconhece como data em qualquer idioma da planilha.
            "Data criação": lambda r: _dt(r["criado"], "%Y-%m-%d %H:%M:%S"),
            # Na exportação do CRM esta coluna é texto 'dd/mm/aaaa hh:mm': o apóstrofo mantém como texto.
            "Data última modificação": lambda r: ("'" + _dt(r["modificado"], "%d/%m/%Y %H:%M")) if _dt(r["modificado"], "%d/%m/%Y %H:%M") else "",
            "Potência": lambda r: _num_ou_none(r["kwp"]),
            "Valor": lambda r: _num_ou_none(r["valor"]),
            "Status": lambda r: texto(r["status"]),
            "Cliente": lambda r: texto(r["cliente_nome"]).upper(),
            "Integrador Fantasia": lambda r: texto(r["integrador"]),
            "Integrador Razão Social": lambda r: texto(r["razao_social"]),
            "Integrador CNPJ": lambda r: texto(r["cnpj"]),
            "Integrador Cidade": lambda r: texto(r["cidade"]).upper(),
            "Integrador UF": lambda r: texto(r["uf"]).upper(),
            "Integrador Consultor": lambda r: texto(r["consultor_integrador"]).upper(),
            "Responsável pelo Orçamento": lambda r: texto(r["consultor"]).upper(),
            "Usuário Responsável Orçamento": lambda r: texto(r["consultor"]).upper(),
            "Usuário Criação": lambda r: texto(r["vendedor"]).upper(),
        },
        "opcao_escrita": "USER_ENTERED",
    },
    "painel": {
        "codigo": ["codigo"],
        "atualizaveis": {
            "status": (["status"], "exato", lambda r: texto(r["status"])),
            "valor": (["valor"], "numero", lambda r: r["valor"]),
            # O hash do cliente da base foi calculado de outro jeito (CPF/nome): só preenche se vazio.
            "cliente_id": (["cliente_id"], "se_vazio", lambda r: texto(r["cliente_hash"])),
        },
        "nova": {
            "codigo": lambda r: r["codigo"],
            "data_criacao": lambda r: _dt(r["criado"], "%Y-%m-%d"),
            "data_modificacao": lambda r: _dt(r["modificado"], "%Y-%m-%d"),
            "consultor": lambda r: _titulo(r["consultor"]),
            "status": lambda r: texto(r["status"]),
            "valor": lambda r: txt_num(_num_ou_none(r["valor"])),
            "potencia_kwp": lambda r: _kwp_txt(r["kwp"]),
            "cidade": lambda r: _titulo(r["cidade"]),
            "cliente_id": lambda r: texto(r["cliente_hash"]),
            "integrador": lambda r: texto(r["integrador"]),
            "uf": lambda r: texto(r["uf"]).upper(),
            "regiao": lambda r: _titulo(r["regiao"]),
            "origem": lambda r: texto(r["origem"]),
            "motivo_perda": lambda r: texto(r["motivo_perda"]),
        },
        "opcao_escrita": "RAW",
    },
}


def colunas_proibidas(cab: list) -> list:
    """Índices (base 0) das colunas de COLUNAS_PROIBIDAS presentes no cabeçalho."""
    alvo = {normaliza(c) for c in COLUNAS_PROIBIDAS}
    return [i for i, c in enumerate(cab) if normaliza(c) in alvo]


def detectar_layout(cab: list) -> str:
    nomes = {str(c).strip() for c in cab}
    if "codigo" in nomes or "data_criacao" in nomes:  # painel: nomes minúsculos com "_"
        return "painel"
    if any(normaliza(c) == "codigo" for c in nomes):  # CRM: "Código"
        return "crm"
    raise ValueError("A aba de leitura não tem a coluna 'Código' (CRM) nem 'codigo' (painel) na linha 1.")


# ---------------------------------------------------------------- lógica pura
def calcular(cab: list, linhas: list, reg: pd.DataFrame, agora: str) -> dict:
    """Compara a aba de leitura (cabeçalho + linhas, valores crus) com os registros da extração.

    Devolve as células a alterar, as linhas novas, o log e um resumo. Não toca em planilha.
    """
    layout = detectar_layout(cab)
    L = LAYOUTS[layout]
    idx = {}
    for i, c in enumerate(cab):
        idx.setdefault(normaliza(c), i)

    def col(nomes):
        for n in nomes:
            if normaliza(n) in idx:
                return idx[normaliza(n)]
        return None

    c_cod = col(L["codigo"])
    atualizaveis = {campo: (col(nomes), modo, f) for campo, (nomes, modo, f) in L["atualizaveis"].items()}
    atualizaveis = {k: v for k, v in atualizaveis.items() if v[0] is not None}

    pos, duplicados = {}, 0
    for i, l in enumerate(linhas):
        k = codigo(l[c_cod] if c_cod < len(l) else "")
        if not k:
            continue
        if k in pos:
            duplicados += 1
        else:
            pos[k] = i

    celulas, novas, registro_log = [], [], []
    alterados, contagem, iguais = set(), {}, 0
    for r in reg.to_dict("records"):
        cod = r["codigo"]
        if cod in pos:
            linha = linhas[pos[cod]]
            mudou = False
            for campo, (c, modo, f) in atualizaveis.items():
                atual = linha[c] if c < len(linha) else ""
                novo = f(r)
                if modo == "numero":
                    novo = _num_ou_none(novo)
                    if novo is None:
                        continue  # extração sem valor: não apaga o que existe
                    novo = round(novo, 2)
                    ant = numero(atual)
                    if ant is not None and abs(ant - novo) < 0.005:
                        continue
                    valor_cel = novo if layout == "crm" else txt_num(novo)
                    antes, depois = (txt_num(ant) if ant is not None else texto(atual)), txt_num(novo)
                else:
                    if not novo:
                        continue  # extração sem o dado: não apaga o que existe
                    if modo == "exato" and texto(atual) == novo:
                        continue
                    if modo == "texto" and normaliza(atual) == normaliza(novo):
                        continue
                    if modo == "se_vazio" and texto(atual):
                        continue
                    valor_cel, antes, depois = novo, texto(atual), novo
                celulas.append((pos[cod] + 2, c + 1, valor_cel))  # linha 1 = cabeçalho
                registro_log.append([agora, cod, "ATUALIZADO", campo, antes, depois])
                contagem[campo] = contagem.get(campo, 0) + 1
                mudou = True
            if mudou:
                alterados.add(cod)
            else:
                iguais += 1
            continue

        nova = [""] * len(cab)
        for nome, f in L["nova"].items():
            c = idx.get(normaliza(nome))
            if c is not None:
                v = f(r)
                nova[c] = "" if v is None else v
        novas.append((int(cod) if cod.isdigit() else 0, nova))
        registro_log.append([agora, cod, "INSERIDO", "orçamento", "",
                             f"Status: {texto(r['status'])} | Valor: {txt_num(_num_ou_none(r['valor']))}"
                             f" | Responsável: {texto(r['consultor']) or '(sem consultor)'}"])

    novas.sort(key=lambda x: x[0], reverse=True)  # mais recentes no topo, como a base
    if L["opcao_escrita"] == "USER_ENTERED":
        novas_linhas = [[_sem_formula(v) for v in n] for _, n in novas]
        celulas = [(a, b, _sem_formula(v)) for a, b, v in celulas]
    else:
        novas_linhas = [[str(v) for v in n] for _, n in novas]

    partes = ", ".join(f"{n} {campo}" for campo, n in contagem.items())
    resumo = (f"{len(reg)} orçamentos na extração: {len(alterados)} atualizados"
              f"{' (' + partes + ')' if partes else ''}, {len(novas_linhas)} inseridos, {iguais} sem mudança.")
    if duplicados:
        resumo += f" Atenção: {duplicados} códigos repetidos na aba de leitura."
    return {
        "layout": layout, "celulas": celulas, "novas": novas_linhas, "log": registro_log,
        "atualizados": len(alterados), "inseridos": len(novas_linhas), "iguais": iguais,
        "duplicados": duplicados, "resumo": resumo, "opcao_escrita": L["opcao_escrita"],
    }


# ---------------------------------------------------------------- Google Sheets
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


def _gravar_log(planilha, linhas_log: list) -> None:
    if not linhas_log:
        return
    ws = _aba(planilha, ABA_LOG, 2, len(CAB_LOG))
    if not ws.row_values(1):
        ws.update(values=[CAB_LOG], range_name="A1", value_input_option="RAW")
    for i in range(0, len(linhas_log), 5000):
        ws.append_rows(linhas_log[i:i + 5000], value_input_option="RAW",
                       insert_data_option="INSERT_ROWS", table_range="A1")


def publicar(resumo=None) -> dict:
    from gspread.utils import ValueRenderOption, rowcol_to_a1

    from scripts.transformar_dados import registros

    utils.carregar_env()
    cfg = utils.carregar_config()
    sid = os.environ.get("GOOGLE_SHEETS_LEITURA_ID", "").strip()
    if not sid:
        raise RuntimeError("GOOGLE_SHEETS_LEITURA_ID (Sheet de leitura) não definido no .env")
    nome_aba = os.environ.get("SHEET_LEITURA", cfg["abas"].get("leitura", "Orçamentos"))
    fuso = ZoneInfo(os.environ.get("PIPELINE_TIMEZONE", "America/Cuiaba"))

    def ler(nome):
        caminho = utils.RAW_DIR / nome
        return pd.read_csv(caminho, dtype=str, keep_default_na=False) if caminho.is_file() else pd.DataFrame()

    reg = registros(ler("orcamentos.csv"), ler("integradores.csv"))
    if reg.empty:
        raise RuntimeError("Extração sem orçamentos válidos: nada sincronizado, o Sheet de leitura foi mantido.")

    planilha = utils.cliente_sheets().open_by_key(sid)
    ws = planilha.worksheet(nome_aba)
    valores = ws.get_all_values(value_render_option=ValueRenderOption.unformatted)
    if not valores or not any(str(v).strip() for v in valores[0]):
        raise RuntimeError(f"Aba '{nome_aba}' do Sheet de leitura sem cabeçalho: carregue a base antes.")
    removidas = colunas_proibidas(valores[0])
    if removidas:
        nomes = [valores[0][i] for i in removidas]
        for i in sorted(removidas, reverse=True):  # da direita para a esquerda
            ws.delete_columns(i + 1)
        log.info("LGPD: colunas removidas do Sheet de leitura: %s", nomes)
        valores = ws.get_all_values(value_render_option=ValueRenderOption.unformatted)
    cab, linhas = valores[0], valores[1:]

    agora = datetime.now(fuso).strftime("%Y-%m-%d %H:%M:%S")
    r = calcular(cab, linhas, reg, agora)
    opcao = r["opcao_escrita"]

    # 1) Atualizações (antes de inserir linhas, para os números de linha continuarem certos).
    if r["celulas"]:
        dados = [{"range": rowcol_to_a1(lin, col), "values": [[v]]} for lin, col, v in r["celulas"]]
        for i in range(0, len(dados), 2000):
            ws.batch_update(dados[i:i + 2000], value_input_option=opcao)
    # 2) Orçamentos novos no topo (herdam a formatação da linha de baixo).
    if r["novas"]:
        ws.insert_rows(r["novas"], row=2, value_input_option=opcao, inherit_from_before=False)
    # 3) Log e status.
    _gravar_log(planilha, r["log"])
    if removidas:
        r["resumo"] += " Colunas removidas (LGPD): " + ", ".join(nomes) + "."
    total = len(linhas) + r["inseridos"]
    status = [["ultima_atualizacao", "linhas", "resumo"], [agora, str(total), r["resumo"]]]
    escrever(_aba(planilha, ABA_STATUS, 2, 3), status)

    log.info("Sheet de leitura (%s, layout %s): %s", nome_aba, r["layout"], r["resumo"])
    return {**(resumo or {}), "publicado": total, "atualizados": r["atualizados"], "inseridos": r["inseridos"]}
