from comex.interacao import valor_selecionado


class AttrDict(dict):
    """Imita o AttributeDict do Streamlit (dicionário que também responde a atributos)."""

    __getattr__ = dict.get


def test_le_o_valor_clicado():
    evento = {"selection": {"ncm_sel": [{"ncm": "27090010"}]}}
    assert valor_selecionado(evento, "ncm_sel", "ncm") == "27090010"


def test_funciona_com_objeto_estilo_attributedict():
    evento = AttrDict(selection=AttrDict(uf_sel=[AttrDict(uf="PR")]))
    assert valor_selecionado(evento, "uf_sel", "uf") == "PR"


def test_sem_selecao_devolve_none():
    assert valor_selecionado({"selection": {"ncm_sel": []}}, "ncm_sel", "ncm") is None
    assert valor_selecionado({"selection": {}}, "ncm_sel", "ncm") is None
    assert valor_selecionado({}, "ncm_sel", "ncm") is None


def test_formato_inesperado_nao_derruba_a_tela():
    assert valor_selecionado(None, "ncm_sel", "ncm") is None
    assert valor_selecionado("lixo", "ncm_sel", "ncm") is None
    assert valor_selecionado({"selection": {"ncm_sel": [{"outro": 1}]}}, "ncm_sel", "ncm") is None
    assert valor_selecionado({"selection": {"ncm_sel": [{"ncm": None}]}}, "ncm_sel", "ncm") is None


from comex.interacao import opcoes_busca


def _achados(n):
    return [{"ncm": f"8703{i:04d}", "descricao": f"Automóveis tipo {i}"} for i in range(n)]


def test_sugestoes_mostram_codigo_e_nome_completo():
    opcoes = opcoes_busca("automóveis", _achados(2), limite=30)
    assert opcoes == [("87030000 · Automóveis tipo 0", "87030000"),
                      ("87030001 · Automóveis tipo 1", "87030001")]


def test_codigo_curto_oferece_o_grupo_inteiro_primeiro():
    opcoes = opcoes_busca("8703", _achados(3), limite=30)
    assert opcoes[0] == ("Todos os produtos que começam com 8703 (3 produtos)", "8703")
    assert [v for _, v in opcoes[1:]] == ["87030000", "87030001", "87030002"]


def test_codigo_completo_ou_unico_nao_oferece_grupo():
    assert opcoes_busca("87030000", _achados(1), limite=30) == [("87030000 · Automóveis tipo 0", "87030000")]
    assert opcoes_busca("8703", _achados(1), limite=30)[0][1] == "87030000"


def test_excesso_de_resultados_e_cortado_e_avisado():
    opcoes = opcoes_busca("automóveis", _achados(31), limite=30)
    assert len(opcoes) == 31  # 30 produtos + a linha de aviso
    assert opcoes[-1][1] == ""
    assert "refinar" in opcoes[-1][0]
    grupo = opcoes_busca("8703", _achados(31), limite=30)
    assert "mostrando 30 de mais" in grupo[0][0] and grupo[-1][1] != ""


def test_sem_achados_nao_ha_sugestoes():
    assert opcoes_busca("zzz", [], limite=30) == []
