import pytest

from comex import consultas


def test_meses_disponiveis_mostra_ano_incompleto(con):
    assert consultas.meses_disponiveis(con, "EXP") == {2024: 12, 2025: 6}


def test_periodo_comparavel_usa_so_os_meses_dos_dois_anos(con):
    assert consultas.periodo_comparavel(con, "EXP", 2024, 2025) == (1, 6)


def test_periodo_comparavel_falha_se_faltar_o_ano(con):
    with pytest.raises(ValueError, match="Não há dados"):
        consultas.periodo_comparavel(con, "EXP", 2020, 2025)


def test_crescimento_compara_o_mesmo_periodo(con):
    # Meses 1-6: o fob de 2024 em dezembro e setembro NÃO pode entrar na base.
    ini, fim = consultas.periodo_comparavel(con, "EXP", 2024, 2025)
    linhas = consultas.crescimento_ncm(con, "EXP", 2024, 2025, ini, fim, min_fob_base=0)
    por_ncm = {linha["ncm"]: linha for linha in linhas}

    telecom = por_ncm["85176255"]
    assert telecom["fob_base"] == 1_000_000
    assert telecom["fob_comp"] == 3_000_000
    assert telecom["variacao_abs"] == 2_000_000
    assert telecom["variacao_pct"] == 200.0
    assert telecom["descricao"].startswith("Aparelhos de telecomunicação")

    soja = por_ncm["12019000"]
    assert soja["fob_base"] == 2_000_000  # só março, setembro ficou de fora
    assert soja["variacao_pct"] == -50.0


def test_crescimento_ordena_pelo_maior_aumento_absoluto(con):
    linhas = consultas.crescimento_ncm(con, "EXP", 2024, 2025, 1, 6, min_fob_base=0)
    assert linhas[0]["ncm"] == "85176255"
    assert linhas[-1]["ncm"] == "12019000"  # a única que caiu


def test_ncm_nova_tem_percentual_nulo_e_cai_no_filtro_de_minimo(con):
    com_minimo = consultas.crescimento_ncm(con, "EXP", 2024, 2025, 1, 6, min_fob_base=100_000)
    assert "99999999" not in {linha["ncm"] for linha in com_minimo}

    sem_minimo = consultas.crescimento_ncm(con, "EXP", 2024, 2025, 1, 6, min_fob_base=0)
    nova = next(linha for linha in sem_minimo if linha["ncm"] == "99999999")
    assert nova["fob_base"] == 0
    assert nova["variacao_pct"] is None
    assert "não encontrada" in nova["descricao"]


def test_crescimento_filtra_por_uf_e_por_porto(con):
    so_sp = consultas.crescimento_ncm(con, "EXP", 2024, 2025, 1, 6, uf="sp", min_fob_base=0)
    assert [linha["ncm"] for linha in so_sp] == ["85176255"]

    so_paranagua = consultas.crescimento_ncm(
        con, "EXP", 2024, 2025, 1, 6, urf="0917800", min_fob_base=0
    )
    assert {linha["ncm"] for linha in so_paranagua} == {"12019000", "99999999"}


def test_valor_malicioso_no_filtro_nao_quebra_nem_vaza_dados(con):
    linhas = consultas.crescimento_ncm(
        con, "EXP", 2024, 2025, 1, 6, uf="SP'; DROP TABLE movimentos; --", min_fob_base=0
    )
    assert linhas == []
    (total,) = con.execute("SELECT count(*) FROM movimentos").fetchone()
    assert total == 9


def test_divisao_modal_soma_100_por_cento(con):
    linhas = consultas.divisao_modal(con, "IMP", 2025)
    assert sum(linha["pct_fob"] for linha in linhas) == pytest.approx(100.0, abs=0.2)
    aerea = next(linha for linha in linhas if linha["via"] == "AEREA")
    assert aerea["fob"] == 900_000
    assert aerea["pct_fob"] == 90.0


def test_divisao_modal_filtra_por_prefixo_de_ncm(con):
    linhas = consultas.divisao_modal(con, "EXP", 2024, ncm="1201")
    assert [linha["via"] for linha in linhas] == ["MARITIMA"]


def test_principais_paises_aceita_prefixo_e_calcula_participacao(con):
    linhas = consultas.principais_paises(con, "IMP", "8517", 2025)
    assert [linha["pais"] for linha in linhas] == ["China", "Estados Unidos"]
    assert linhas[0]["pct_fob"] == 90.0


def test_fluxo_invalido(con):
    with pytest.raises(ValueError, match="EXP ou IMP"):
        consultas.meses_disponiveis(con, "XXX")


def test_ncm_precisa_ser_numerico(con):
    with pytest.raises(ValueError, match="só dígitos"):
        consultas.principais_paises(con, "EXP", "8517%", 2024)


def test_crescimento_ordem_queda_traz_quem_mais_caiu_primeiro(con):
    linhas = consultas.crescimento_ncm(con, "EXP", 2024, 2025, 1, 6, min_fob_base=0, ordem="queda")
    assert linhas[0]["ncm"] == "12019000"  # a única que caiu
    assert linhas[0]["variacao_abs"] == -1_000_000


def test_crescimento_ordem_invalida(con):
    with pytest.raises(ValueError, match="ordem"):
        consultas.crescimento_ncm(con, "EXP", 2024, 2025, ordem="qualquer")


def test_ufs_disponiveis_traz_nome_quando_existe(con):
    ufs = {u["sigla"]: u["nome"] for u in consultas.ufs_disponiveis(con)}
    assert ufs == {"PR": "Paraná", "SP": "São Paulo"}


def test_total_periodo_respeita_meses_e_uf(con):
    assert consultas.total_periodo(con, "EXP", 2024, 1, 12) == 4_500_000
    assert consultas.total_periodo(con, "EXP", 2024, 1, 6) == 3_000_000  # jan + mar
    assert consultas.total_periodo(con, "EXP", 2024, 1, 12, uf="sp") == 1_500_000
    assert consultas.total_periodo(con, "EXP", 2019) == 0


def test_serie_mensal_devolve_um_ponto_por_ano_e_mes(con):
    pontos = consultas.serie_mensal(con, "EXP", [2024, 2025])
    assert (2024, 1, 1_000_000) in {(p["ano"], p["mes"], p["fob"]) for p in pontos}
    assert {p["ano"] for p in pontos} == {2024, 2025}
    assert max(p["mes"] for p in pontos if p["ano"] == 2025) == 6  # ano incompleto: sem mês 7+


def test_serie_mensal_filtra_por_ncm_e_valida_entrada(con):
    so_soja = consultas.serie_mensal(con, "EXP", [2024], ncm="1201")
    assert sum(p["fob"] for p in so_soja) == 3_000_000
    assert consultas.serie_mensal(con, "EXP", []) == []
    with pytest.raises(ValueError, match="só dígitos"):
        consultas.serie_mensal(con, "EXP", [2024], ncm="12%")


def test_ranking_ufs_ordena_e_calcula_participacao(con):
    linhas = consultas.ranking_ufs(con, "EXP", 2024, 2025, 1, 6)
    assert [linha["uf"] for linha in linhas] == ["SP", "PR"]  # 2025: SP 3,0 mi; PR 1,7 mi
    sp, pr = linhas
    assert sp["nome"] == "São Paulo"
    assert (sp["fob_base"], sp["fob_comp"], sp["variacao_abs"]) == (1_000_000, 3_000_000, 2_000_000)
    assert sp["variacao_pct"] == 200.0
    assert sp["participacao_pct"] + pr["participacao_pct"] == pytest.approx(100.0, abs=0.2)
    assert pr["fob_base"] == 2_000_000 and pr["fob_comp"] == 1_700_000  # soja + NCM nova


def test_ranking_ufs_filtra_por_ncm_e_valida_entrada(con):
    so_soja = consultas.ranking_ufs(con, "EXP", 2024, 2025, 1, 6, ncm="1201")
    assert [linha["uf"] for linha in so_soja] == ["PR"]
    with pytest.raises(ValueError, match="só dígitos"):
        consultas.ranking_ufs(con, "EXP", 2024, 2025, ncm="12%")
    with pytest.raises(ValueError, match="EXP ou IMP"):
        consultas.ranking_ufs(con, "XXX", 2024, 2025)
