"""Testes do painel Streamlit: simulam o usuário mexendo nos filtros, com dados fictícios."""

from pathlib import Path

import duckdb
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from comex import carga

PAINEL = str(Path(__file__).resolve().parents[1] / "src" / "comex" / "painel.py")


def por_nome(elementos, rotulo):
    """Acha um widget pelo nome (a posição na lista muda conforme o layout)."""
    return next(e for e in elementos if e.label == rotulo)


def todo_html(app) -> str:
    """Junta o texto de todos os blocos markdown/HTML e legendas da tela."""
    return "\n".join([m.value for m in app.markdown] + [c.value for c in app.caption])


@pytest.fixture
def app(pasta_dados, tmp_path, monkeypatch):
    db = tmp_path / "painel.duckdb"
    con = duckdb.connect(str(db))
    carga.carregar_tudo(con, pasta_dados)
    con.close()
    monkeypatch.setenv("COMEX_DB", str(db))
    return AppTest.from_file(PAINEL, default_timeout=30)


def test_abre_sem_erro_e_mostra_resumo_do_periodo_comparavel(app):
    app.run()
    assert not app.exception
    html = todo_html(app)
    assert "Período comparado: Jan a Jun" in html
    assert "Ano incompleto nos dados: 2025" in html
    assert "Dados de jan/2024 a jun/2025" in html
    rotulos = [m.label for m in app.metric]
    assert rotulos == ["Exportação 2024", "Exportação 2025", "Variação"]
    # meses 1-6: 2024 = US$ 3,0 mi (jan + mar) e 2025 = US$ 4,0 mi (soma até junho: 3+1)
    # 2025 inclui o NCM novo (0,7 mi): 3,0 + 1,0 + 0,7 = 4,7 mi
    assert app.metric[0].value == "US$ 3,0 mi"
    assert app.metric[1].value == "US$ 4,7 mi"


def test_filtro_de_uf_muda_os_totais(app):
    app.run()
    app.sidebar.selectbox[2].set_value("SP").run()
    assert not app.exception
    assert app.metric[0].value == "US$ 1,0 mi"
    assert app.metric[1].value == "US$ 3,0 mi"


def test_importacao_com_um_so_ano_avisa_em_vez_de_quebrar(app):
    app.run()
    por_nome(app.sidebar.segmented_control, "Fluxo").set_value("IMP").run()
    assert not app.exception
    assert "pelo menos dois anos" in app.warning[0].value


def test_mesmo_ano_nos_dois_lados_avisa(app):
    app.run()
    app.sidebar.selectbox[1].set_value(2025).run()
    assert not app.exception
    assert "dois anos diferentes" in app.warning[0].value


def test_busca_por_nome_mostra_resultado_com_descricao_completa(app):
    app.run()
    app.text_input(key="busca_modal").input("soja").run()
    assert not app.exception
    caixa = app.selectbox(key="busca_modal_resultado")
    assert any("12019000 · Soja, mesmo triturada, exceto para semeadura" == o for o in caixa.options)
    caixa.set_value("12019000").run()
    assert not app.exception
    html = todo_html(app)
    assert "NCM 12019000" in html
    assert "Soja, mesmo triturada, exceto para semeadura" in html  # nome completo


def test_busca_sem_resultado_orienta_em_vez_de_dar_erro(app):
    app.run()
    app.text_input(key="busca_modal").input("zzzxyz").run()
    assert not app.exception
    assert not app.error
    assert any("Nenhum produto encontrado" in w.value for w in app.warning)


def test_busca_aceita_apelido_e_codigo(app):
    app.run()
    app.text_input(key="busca_paises").input("8517").run()
    assert not app.exception
    assert any("NCM 85176255" in c.value for c in app.caption)


def test_busca_com_caracteres_estranhos_nao_quebra(app):
    app.run()
    app.text_input(key="busca_mensal").input("85%_'; --").run()
    assert not app.exception
    assert not app.error


def test_alternar_para_quedas_nao_quebra(app):
    app.run()
    por_nome(app.segmented_control, "Mostrar").set_value("queda").run()
    assert not app.exception


def test_banco_inexistente_mostra_instrucao(monkeypatch, tmp_path):
    monkeypatch.setenv("COMEX_DB", str(tmp_path / "nao_existe.duckdb"))
    app = AppTest.from_file(PAINEL, default_timeout=30).run()
    assert not app.exception
    assert "comex carregar" in app.error[0].value


def test_quedas_mostram_o_ncm_que_caiu(app):
    app.run()
    por_nome(app.segmented_control, "Mostrar").set_value("queda").run()
    assert not app.exception
    tabelas = [df.value for df in app.dataframe]
    assert tabelas, "esperava a tabela de crescimento"
    assert tabelas[0]["NCM"].iloc[0] == "12019000"  # soja: a única que caiu
    assert tabelas[0]["Variação %"].iloc[0] == "-50,0%"


def test_destaques_mostram_maior_alta_queda_e_via(app):
    app.run()
    html = todo_html(app)
    assert "Maior alta" in html and "Aparelhos de telecomunicação" in html
    assert "Maior queda" in html and "Soja, mesmo triturada" in html
    assert "Via dominante em 2025" in html


def test_ficha_do_produto_abre_ao_escolher_um_ncm(app):
    app.run()
    assert "Ficha do produto ·" not in todo_html(app)
    app.selectbox(key="produto").set_value("85176255").run()
    assert not app.exception
    html = todo_html(app)
    assert "Ficha do produto · NCM 85176255" in html
    assert "Aparelhos de telecomunicação" in html
    assert "Vias de transporte (2025" in html


def test_ficha_fecha_ao_limpar_o_seletor(app):
    app.run()
    app.selectbox(key="produto").set_value("85176255").run()
    app.selectbox(key="produto").set_value(None).run()
    assert not app.exception
    assert "Ficha do produto ·" not in todo_html(app)


def test_ficha_some_se_o_produto_sai_do_ranking(app):
    """Filtrar uma UF onde o NCM não existe tira ele do ranking: a ficha antiga não pode ficar presa."""
    app.run()
    app.selectbox(key="produto").set_value("85176255").run()  # telecom: só existe em SP
    assert "Ficha do produto · NCM 85176255" in todo_html(app)
    app.sidebar.selectbox[2].set_value("PR").run()
    assert not app.exception
    assert "Ficha do produto · NCM 85176255" not in todo_html(app)


def test_link_com_produto_abre_a_ficha(app):
    app.query_params["produto"] = "85176255"
    app.run()
    assert not app.exception
    assert "Ficha do produto · NCM 85176255" in todo_html(app)


def test_link_com_produto_invalido_e_ignorado(app):
    app.query_params["produto"] = "00000000"
    app.run()
    assert not app.exception
    assert "Ficha do produto ·" not in todo_html(app)


def test_abrir_a_ficha_grava_o_codigo_curto_na_url(app):
    app.run()
    app.selectbox(key="produto").set_value("12019000").run()
    assert not app.exception
    assert app.query_params["produto"] in ("12019000", ["12019000"])


def test_link_com_uf_aplica_o_filtro(app):
    app.query_params["uf"] = "SP"
    app.run()
    assert not app.exception
    assert app.sidebar.selectbox[2].value == "SP"
    assert app.metric[0].value == "US$ 1,0 mi"  # só São Paulo


def test_link_com_uf_invalida_e_ignorado(app):
    app.query_params["uf"] = "ZZ"
    app.run()
    assert not app.exception
    assert app.sidebar.selectbox[2].value is None


def test_link_com_fluxo_e_anos(app):
    app.query_params["fluxo"] = "IMP"
    app.run()
    assert not app.exception
    assert por_nome(app.sidebar.segmented_control, "Fluxo").value == "IMP"


def test_link_com_valores_invalidos_cai_no_padrao(app):
    app.query_params["fluxo"] = "XXX"
    app.query_params["comp"] = "abc"
    app.query_params["base"] = "1900"
    app.run()
    assert not app.exception
    assert por_nome(app.sidebar.segmented_control, "Fluxo").value == "EXP"
    assert por_nome(app.sidebar.selectbox, "Ano de comparação").value == 2025


def test_aba_por_uf_mostra_ranking_e_tabela(app):
    app.run()
    assert not app.exception
    tabelas = {tuple(df.value.columns[:2]): df.value for df in app.dataframe}
    uf = tabelas[("UF", "Nome")]
    assert list(uf["UF"]) == ["SP", "PR"]
    assert uf["Nome"].iloc[0] == "São Paulo"
