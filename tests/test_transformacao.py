import pandas as pd


from scripts.transformar_dados import COLUNAS_SAIDA, montar, titulo

ORC = pd.DataFrame({
    "id": ["10", "11", "12", "12"],
    "nome": ["A", "B", "C", "C2"],
    "criado_em": ["2026-11-18T10:21:07-03:00", "2026-12-01T08:00:00-03:00", "2026-12-02T09:00:00-03:00", "2026-12-02T09:00:00-03:00"],
    "atualizado_em": ["2026-11-20T16:02:41-03:00", "", "", "2026-12-03T09:00:00-03:00"],
    "cliente_id": ["9", "", "7", "7"],
    "cliente_nome": ["JOSE", "MARIA SILVA", "X", "X"],
    "vendedor_id": ["3", "4", "5", "5"],
    "vendedor_nome": ["INTEGRADOR USER", "ANA VENDEDORA", "Y", "Y"],
    "regiao_nome": ["IMPERATRIZ", "", "", ""],
    "unidade_id": ["100", "1", "999", "999"],
    "unidade_nome": ["Integrador X", "CD SOLAR DISTRIBUIDORA", "Z", "Z"],
    "status_nome": ["Proposta emitida", "Proposta ganha", "Pendente", "Fechamento"],
    "valor": ["23890.5", "1234.567", "", "10"],
    "kwp": ["6.6", "1.234", "", "2"],
    "origem_nome": ["", "", "", ""],
    "motivo_perda_tipo": ["", "", "", ""],
}, dtype=str)
INTEG = pd.DataFrame({"unidade_id": ["100", "101"], "consultor_nome": ["JOÃO CONSULTOR", "OUTRO"],
                      "cidade": ["CUIABÁ", "X"], "uf": ["mt", "go"]}, dtype=str)


def test_montar():
    s = montar(ORC, INTEG)
    assert list(s.columns) == COLUNAS_SAIDA
    assert len(s) == 3  # id 12 duplicado: fica a última ocorrência
    r = s.set_index("codigo")
    assert r.loc["10", "consultor"] == "João Consultor"       # via Integradores
    assert r.loc["11", "consultor"] == "Ana Vendedora"        # unidade 1: vendedor é o consultor
    assert r.loc["12", "consultor"] == "Y"                    # integrador sem consultor: seller
    assert r.loc["12", "status"] == "Fechamento"
    assert r.loc["10", "data_criacao"] == "2026-11-18"
    assert r.loc["10", "cidade"] == "Cuiabá" and r.loc["10", "uf"] == "MT"
    assert r.loc["11", "valor"] == 1234.57                    # arredonda; ponto é decimal
    assert r.loc["11", "potencia_kwp"] == 1.234               # não vira 1234
    assert len(r.loc["10", "cliente_id"]) == 10 and "JOSE" not in s.to_csv()
    assert "MARIA" not in s.to_csv()
    assert list(s["codigo"]) == ["12", "11", "10"]            # mais recentes primeiro


def test_sem_integradores():
    s = montar(ORC, pd.DataFrame())
    assert (s.set_index("codigo").loc["10", "consultor"]) == "Integrador User"  # seller


def test_consultor_da_extracao_tem_prioridade():
    orc = ORC.assign(consultor=["CONSULTOR APPSCRIPT", "", "", ""])
    r = montar(orc, INTEG).set_index("codigo")
    assert r.loc["10", "consultor"] == "Consultor Appscript"
    assert r.loc["11", "consultor"] == "Ana Vendedora"


def test_titulo():
    assert titulo("JOÃO DA SILVA") == "João Da Silva" and titulo("") == ""
