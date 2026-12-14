import pytest

from comex import formato


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (4_321_518_114, "US$ 4,32 bi"),
        (439_114_871, "US$ 439,1 mi"),
        (700_000, "US$ 700 mil"),
        (950, "US$ 950"),
        (-1_000_000, "-US$ 1,0 mi"),
        (0, "US$ 0"),
        (None, "—"),
    ],
)
def test_usd_compacto(valor, esperado):
    assert formato.usd_compacto(valor) == esperado


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [(107.5, "+107,5%"), (-50.0, "-50,0%"), (0.0, "+0,0%"), (1234.5, "+1.234,5%"), (None, "—")],
)
def test_variacao_pct(valor, esperado):
    assert formato.variacao_pct(valor) == esperado


def test_percentual():
    assert formato.percentual(71.8) == "71,8%"
    assert formato.percentual(None) == "—"


def test_rotulo_ncm_corta_descricao_longa():
    curto = formato.rotulo_ncm("12019000", "Soja")
    assert curto == "12019000 · Soja"
    longo = formato.rotulo_ncm("23040090", "Bagaços e outros resíduos sólidos, da extração do óleo de soja", 30)
    assert longo.endswith("…") and len(longo) == len("23040090 · ") + 30


def test_inteiro():
    assert formato.inteiro(4_321_518_114) == "4.321.518.114"
    assert formato.inteiro(-1) == "-1"
    assert formato.inteiro(None) == "—"


def test_cartao_html_escapa_texto_vindo_dos_dados():
    html = formato.cartao_html("alta", "Maior alta", '<script>alert(1)</script> & "x"', "<b>NCM</b>")
    assert "<script>" not in html and "<b>" not in html
    assert "&lt;script&gt;" in html and "&amp;" in html
    assert 'class="cartao alta"' in html


def test_cartao_html_recusa_tom_desconhecido():
    with pytest.raises(ValueError, match="tom inválido"):
        formato.cartao_html('x" onclick="evil()', "t", "v", "d")


def test_nome_via_ganha_acento_e_nao_quebra_com_nome_novo():
    assert formato.nome_via("MARITIMA") == "Marítima"
    assert formato.nome_via("ferroviaria") == "Ferroviária"
    assert formato.nome_via("CONDUTO/REDE DE TRANSMISSAO") == "Conduto / rede de transmissão"
    assert formato.nome_via("TELEPORTE") == "Teleporte"  # via que ainda não existe
    assert formato.nome_via(None) == "—"
