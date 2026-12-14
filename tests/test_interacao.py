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
