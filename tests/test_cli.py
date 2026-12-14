from comex import cli


def test_tabela_alinha_numeros_a_direita_e_usa_formato_brasileiro():
    linhas = [
        {"ncm": "12019000", "fob": 4_321_518_114, "pct": 8.7},
        {"ncm": "99999999", "fob": 700_000, "pct": None},
    ]
    _, _, primeira, segunda = cli._tabela(linhas).splitlines()
    assert "4.321.518.114" in primeira and "8,7" in primeira
    assert segunda.rstrip().endswith("-")  # valor nulo aparece como '-'
    # alinhado à direita: os dois valores de FOB terminam na mesma coluna
    fim_primeira = primeira.index("4.321.518.114") + len("4.321.518.114")
    fim_segunda = segunda.index("700.000") + len("700.000")
    assert fim_primeira == fim_segunda


def test_tabela_vazia():
    assert cli._tabela([]) == "(nenhum resultado)"


def test_cli_fim_a_fim_com_dados_ficticios(pasta_dados, tmp_path, capsys):
    db = tmp_path / "teste.duckdb"
    base = ["--db", str(db), "--dados", str(pasta_dados)]
    assert cli.main([*base, "carregar"]) == 0
    assert cli.main([*base, "info"]) == 0
    saida = capsys.readouterr().out
    assert "EXP 2025: meses 1 a 6  <- ano INCOMPLETO (até o mês 6)" in saida

    assert cli.main([*base, "crescimento", "exp", "2024", "2025", "--min-fob", "0"]) == 0
    saida = capsys.readouterr().out
    assert "meses 1 a 6" in saida  # usou só o período comparável
    assert "Aparelhos de telecomunicação" in saida


def test_cli_devolve_erro_legivel_sem_traceback(pasta_dados, tmp_path, capsys):
    db = tmp_path / "teste.duckdb"
    base = ["--db", str(db), "--dados", str(pasta_dados)]
    cli.main([*base, "carregar"])
    capsys.readouterr()
    assert cli.main([*base, "crescimento", "EXP", "2019", "2025"]) == 2
    assert "Não há dados" in capsys.readouterr().err


def test_carregar_sem_arquivos_avisa(tmp_path, capsys):
    assert cli.main(["--db", str(tmp_path / "x.duckdb"), "--dados", str(tmp_path), "carregar"]) == 1
    assert "Nenhum arquivo" in capsys.readouterr().out
