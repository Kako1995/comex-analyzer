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
    """Junta o texto de todos os blocos markdown/HTML da tela."""
    return "\n".join(m.value for m in app.markdown)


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
    app.sidebar.radio[0].set_value("IMP").run()
    assert not app.exception
    assert "pelo menos dois anos" in app.warning[0].value


def test_mesmo_ano_nos_dois_lados_avisa(app):
    app.run()
    app.sidebar.selectbox[1].set_value(2025).run()
    assert not app.exception
    assert "dois anos diferentes" in app.warning[0].value


def test_ncm_com_letras_mostra_erro_amigavel(app):
    app.run()
    app.text_input(key="ncm_modal").input("85%").run()
    assert not app.exception
    assert any("só dígitos" in e.value for e in app.error)


def test_alternar_para_quedas_nao_quebra(app):
    app.run()
    por_nome(app.radio, "Mostrar").set_value("queda").run()
    assert not app.exception


def test_banco_inexistente_mostra_instrucao(monkeypatch, tmp_path):
    monkeypatch.setenv("COMEX_DB", str(tmp_path / "nao_existe.duckdb"))
    app = AppTest.from_file(PAINEL, default_timeout=30).run()
    assert not app.exception
    assert "comex carregar" in app.error[0].value


def test_quedas_mostram_o_ncm_que_caiu(app):
    app.run()
    por_nome(app.radio, "Mostrar").set_value("queda").run()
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
