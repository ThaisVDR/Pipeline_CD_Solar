import pandas as pd

from scripts.publicar_sheet_leitura import calcular, para_valores
from scripts.transformar_dados import registros

ORC = pd.DataFrame({
    "id": ["100", "101", "102", "103"],
    "nome": ["Proposta A", "Proposta B", "Proposta C nova", "Proposta D"],
    "criado_em": ["2026-12-01T10:00:00-04:00", "2026-12-01T11:00:00-04:00",
                  "2026-12-04T09:30:00-04:00", "2026-12-01T12:00:00-04:00"],
    "atualizado_em": ["", "", "2026-12-05T08:00:00-04:00", ""],
    "cliente_id": ["1", "2", "3", "4"],
    "cliente_nome": ["JOSE", "maria  silva", "ANA", "PEDRO NOVO"],
    "vendedor_nome": ["V1", "V2", "VENDEDOR SEM CONSULTOR", "V4"],
    "unidade_id": ["50", "50", "77", "50"],
    "unidade_nome": ["INTEG X", "INTEG X", "INTEG SEM CONS", "INTEG X"],
    "status_nome": ["Proposta emitida", "Proposta ganha", "Pendente", "Pendente"],
    "valor": ["1000", "2000.5", "3000", ""],
    "kwp": ["5", "6", "7", "8"],
}, dtype=str)
INTEG = pd.DataFrame({"unidade_id": ["50"], "consultor_nome": ["CONSULTOR ATUAL"],
                      "cidade": ["CUIABÁ"], "uf": ["mt"], "razao_social": ["X LTDA"], "cnpj": ["1"]}, dtype=str)

CAB_CRM = ["Código", "Nome", "Data criação", "Valor", "Status", "Cliente", "Integrador Fantasia",
           "Responsável pelo Orçamento"]
BASE_CRM = [
    [103, "Proposta D", 46357, 500, "Pendente", "PEDRO", "INTEG X", "CONSULTOR ANTIGO"],
    [101, "Proposta B", 46357, "2.000,50", "Proposta ganha", "MARIA SILVA", "INTEG X", "CONSULTOR ANTIGO"],
    [100, "Proposta A", 46357, 900, "Pendente", "JOSE", "INTEG X", "CONSULTOR ANTIGO"],
    [99, "Fora da extração", 46357, 1, "Pendente", "Z", "INTEG X", "QUALQUER"],
]


def _calc(cab, base):
    return calcular(cab, [list(l) for l in base], registros(ORC, INTEG), "2026-12-06 08:15:00")


def test_crm_atualiza_so_status_valor_cliente_nome():
    r = _calc(CAB_CRM, BASE_CRM)
    cel = {(lin, col): v for lin, col, v in r["celulas"]}
    # 100: status e valor mudaram (linha 4 da planilha; Valor = col 4, Status = col 5)
    assert cel[(4, 4)] == 1000.0 and cel[(4, 5)] == "Proposta emitida"
    # 101: nada muda ("2.000,50" == 2000.5; "maria  silva" == "MARIA SILVA")
    assert not any(lin == 3 for lin, _ in cel)
    # 103: valor vazio na extração não apaga; cliente mudou
    assert cel[(2, 6)] == "PEDRO NOVO" and (2, 4) not in cel
    # consultor (col 8) nunca é alterado
    assert not any(col == 8 for _, col in cel)
    assert r["atualizados"] == 2 and r["iguais"] == 1


def test_crm_insere_novo_com_consultor_tratado():
    r = _calc(CAB_CRM, BASE_CRM)
    assert r["inseridos"] == 1
    nova = r["novas"][0]
    assert nova[0] == 102 and nova[1] == "Proposta C nova"
    assert nova[2] == "2026-12-04 09:30:00" and nova[3] == 3000.0
    assert nova[7] == "VENDEDOR SEM CONSULTOR"  # integrador sem consultor -> seller
    tipos = [(l[1], l[2], l[3]) for l in r["log"]]
    assert ("102", "INSERIDO", "orçamento") in tipos
    assert ("100", "ATUALIZADO", "Status") in tipos and ("100", "ATUALIZADO", "Valor") in tipos
    antigo = [l for l in r["log"] if l[1] == "100" and l[3] == "Valor"][0]
    assert antigo[4:] == ["900", "1000"]


def test_segunda_execucao_nao_muda_nada():
    base = [list(l) for l in BASE_CRM]
    r = _calc(CAB_CRM, base)
    for lin, col, v in r["celulas"]:
        base[lin - 2][col - 1] = v
    base = r["novas"] + base
    r2 = _calc(CAB_CRM, base)
    assert r2["celulas"] == [] and r2["novas"] == []


def test_layout_painel():
    cab = ["codigo", "data_criacao", "consultor", "status", "valor", "cliente_id"]
    base = [["100", "2026-12-01", "Antigo", "Pendente", "900", ""],
            ["101", "2026-12-01", "Antigo", "Proposta ganha", "2000.5", "abc"]]
    r = _calc(cab, base)
    cel = {(lin, col): v for lin, col, v in r["celulas"]}
    assert cel[(2, 4)] == "Proposta emitida" and cel[(2, 5)] == "1000"
    assert len(cel[(2, 6)]) == 10          # cliente_id vazio é preenchido
    assert (3, 6) not in cel               # cliente_id existente não muda
    assert not any(col == 3 for _, col in cel)
    assert r["inseridos"] == 2 and all(isinstance(v, str) for n in r["novas"] for v in n)


def test_para_valores():
    v = para_valores(pd.DataFrame({"a": [1.5, float("nan")], "b": ["x", None]}))
    assert v == [["a", "b"], ["1.5", "x"], ["", ""]]


def test_colunas_proibidas():
    from scripts.publicar_sheet_leitura import colunas_proibidas
    cab = ["Código", "Cliente", "Cliente telefone", "Cliente CPF/CNPJ", "Status"]
    assert colunas_proibidas(cab) == [2, 3]
    assert colunas_proibidas(["codigo", "status"]) == []
