from pathlib import Path

import duckdb
import pytest

from comex import carga


def test_carrega_todos_os_arquivos(pasta_dados: Path):
    con = duckdb.connect(":memory:")
    resumo = carga.carregar_tudo(con, pasta_dados)
    assert resumo["EXP_2024.csv"] == 4
    assert resumo["EXP_2025.csv"] == 3
    assert resumo["IMP_2025.csv"] == 2
    assert resumo["NCM.csv"] == 2


def test_codigos_preservam_zeros_a_esquerda(con):
    (urf, mes, via) = con.execute(
        "SELECT urf, mes, via FROM movimentos WHERE fluxo='EXP' AND ano=2024 AND mes=1 LIMIT 1"
    ).fetchone()
    assert urf == "0817600"
    assert mes == 1
    assert via == "04"


def test_acentos_das_tabelas_auxiliares_sao_lidos_em_latin1(con):
    (nome,) = con.execute("SELECT no_pais FROM pais WHERE co_pais = '156'").fetchone()
    assert nome == "Canadá"
    (porto,) = con.execute("SELECT no_urf FROM urf WHERE co_urf = '0917800'").fetchone()
    assert "PARANAGUÁ" in porto


def test_exportacao_nao_tem_frete_e_importacao_tem(con):
    (frete_exp,) = con.execute("SELECT max(vl_frete) FROM movimentos WHERE fluxo='EXP'").fetchone()
    (frete_imp,) = con.execute("SELECT sum(vl_frete) FROM movimentos WHERE fluxo='IMP'").fetchone()
    assert frete_exp is None
    assert frete_imp == 100_000


def test_recarregar_o_mesmo_ano_nao_duplica(pasta_dados: Path):
    con = duckdb.connect(":memory:")
    carga.carregar_tudo(con, pasta_dados)
    carga.carregar_tudo(con, pasta_dados)
    (linhas,) = con.execute("SELECT count(*) FROM movimentos").fetchone()
    assert linhas == 4 + 3 + 2


def test_recusa_arquivo_com_ano_diferente_do_nome(pasta_dados: Path):
    errado = pasta_dados / "brutos" / "EXP_2023.csv"
    errado.write_bytes((pasta_dados / "brutos" / "EXP_2024.csv").read_bytes())  # dados de 2024
    con = duckdb.connect(":memory:")
    with pytest.raises(ValueError, match="CO_ANO diferente"):
        carga.carregar_movimento(con, errado)


def test_recusa_nome_de_arquivo_inesperado(tmp_path: Path):
    con = duckdb.connect(":memory:")
    with pytest.raises(ValueError, match="Nome de arquivo inesperado"):
        carga.carregar_movimento(con, tmp_path / "qualquer.csv")


def test_tabela_com_aspa_solta_na_descricao_nao_perde_a_linha(tmp_path: Path):
    # Caso real: NCM 40118010 do MDIC tem 37" (polegadas) sem escapar dentro do campo.
    arquivo = tmp_path / "VIA.csv"
    conteudo = (
        '"CO_VIA";"NO_VIA"\r\n'
        '"01";"Pneu de 37" e aro de 57" - polegadas"\r\n'
        '"02";"Normal com ""aspas"" escapadas"\r\n'
    )
    arquivo.write_bytes(conteudo.encode("latin-1"))
    con = duckdb.connect(":memory:")
    assert carga.carregar_tabela_auxiliar(con, "via", arquivo) == 2
    nomes = dict(con.execute("SELECT co_via, no_via FROM via").fetchall())
    assert nomes["01"] == 'Pneu de 37" e aro de 57" - polegadas'
    assert nomes["02"] == 'Normal com "aspas" escapadas'


def test_tabela_com_numero_de_colunas_errado_falha_com_mensagem_clara(tmp_path: Path):
    arquivo = tmp_path / "VIA.csv"
    arquivo.write_bytes(b'"CO_VIA";"NO_VIA"\r\n"01";"A";"sobrando"\r\n')
    con = duckdb.connect(":memory:")
    with pytest.raises(ValueError, match="linha 2: registro fora do formato"):
        carga.carregar_tabela_auxiliar(con, "via", arquivo)


def test_valores_na_sem_aspas_viram_nulo(tmp_path: Path):
    # Caso real: NCM 88069100 (drones) vem com NA sem aspas nas colunas vazias.
    arquivo = tmp_path / "VIA.csv"
    conteudo = (
        '"CO_VIA";"NO_VIA";"EXTRA"\r\n'
        '"88";NA;NA\r\n'
        '"89";"Texto com ; ponto e vírgula dentro";"ok"\r\n'
    )
    arquivo.write_bytes(conteudo.encode("latin-1"))
    cabecalho, linhas = carga.ler_tabela_auxiliar(arquivo)
    assert cabecalho == ["CO_VIA", "NO_VIA", "EXTRA"]
    assert linhas[0] == ["88", None, None]
    assert linhas[1] == ["89", "Texto com ; ponto e vírgula dentro", "ok"]


def test_campo_sem_aspas_que_nao_e_na_falha(tmp_path: Path):
    arquivo = tmp_path / "VIA.csv"
    arquivo.write_bytes(b'"CO_VIA";"NO_VIA"\r\n"01";abc\r\n')
    with pytest.raises(ValueError, match="fora do formato"):
        carga.ler_tabela_auxiliar(arquivo)


def test_campo_com_quebra_de_linha_dentro_das_aspas(tmp_path: Path):
    # Caso real: NCM 15132911 tem o nome em inglês numa linha seguinte, dentro das aspas.
    arquivo = tmp_path / "VIA.csv"
    conteudo = (
        '"CO_VIA";"NO_VIA";"ING"\r\n'
        '"01";"Óleo";"\r\nPalm kernel oils"\r\n'
        '"02";"Outro";"Other"\r\n'
    )
    arquivo.write_bytes(conteudo.encode("latin-1"))
    _, linhas = carga.ler_tabela_auxiliar(arquivo)
    assert linhas == [["01", "Óleo", " Palm kernel oils"], ["02", "Outro", "Other"]]
