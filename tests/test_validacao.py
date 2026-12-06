import pandas as pd

from scripts.validar_dados import checar


def _df(**extra):
    base = {"id": ["1", "2"], "criado_em": ["2026-11-18T10:21:07-03:00"] * 2,
            "valor": ["100.5", "200"], "status_nome": ["Proposta emitida"] * 2, "unidade_id": ["1", "5"]}
    base.update(extra)
    return pd.DataFrame(base, dtype=str)


def test_ok():
    assert checar(_df(), ["Proposta emitida"]) == {"erros": [], "avisos": []}


def test_coluna_ausente():
    r = checar(_df().drop(columns=["valor"]))
    assert r["erros"] and "valor" in r["erros"][0]


def test_datas_ilegiveis_param_pipeline():
    r = checar(_df(criado_em=["xx", "yy"]))
    assert any("criado_em" in e for e in r["erros"])


def test_status_e_duplicado_so_avisam():
    r = checar(_df(id=["1", "1"], status_nome=["Novo", "Proposta emitida"]), ["Proposta emitida"])
    assert not r["erros"] and len(r["avisos"]) == 2
