"""Painel Streamlit do Comex Analyzer.

Rode a partir da raiz do projeto:

    streamlit run src/comex/painel.py

O banco padrão é ``dados/comex.duckdb`` (gerado por ``comex carregar``); a variável de ambiente
``COMEX_DB`` aponta para outro. Os cálculos ficam em ``comex.consultas``; este arquivo só
escolhe filtros e desenha.
"""

from __future__ import annotations

import html
import os
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

from comex import consultas
from comex.formato import (
    MESES,
    cartao_html,
    inteiro,
    nome_via,
    percentual,
    rotulo_ncm,
    usd_compacto,
    variacao_pct,
)

RAIZ = Path(__file__).resolve().parents[2]

# Paleta validada (scripts/validate_palette.js da skill dataviz): 5 séries e alta/queda.
AZUL, LARANJA, AQUA, AMARELO, MAGENTA, VERMELHO = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#ec4647",
)
CORES_ANOS = [AZUL, LARANJA, AQUA, AMARELO, MAGENTA]
CINZA_GRADE = "#e3e3e3"
# Eixo em US$ milhões com ponto de milhar (o d3-format do navegador usa vírgula).
EXPR_MILHAR = "replace(format(datum.value, ',.0f'), ',', '.')"
FLUXOS = {"EXP": "Exportação", "IMP": "Importação"}

REPOSITORIO = "https://github.com/Kako1995/comex-analyzer"

# Estilo do painel. Só ajusta aparência: nenhum dado passa por aqui.
CSS = """
<style>
.block-container { max-width: 1240px; padding-top: 1.6rem; padding-bottom: 3rem; }
header[data-testid="stHeader"] { background: transparent; }
footer { visibility: hidden; }

.hero { padding: 1.5rem 1.75rem 1.35rem; border-radius: 16px; margin-bottom: 1.1rem;
        background: linear-gradient(135deg, #0e3d7e 0%, #1757ac 55%, #257de0 100%); color: #fff; }
.hero .kicker { font-size: .78rem; letter-spacing: .12em; text-transform: uppercase; opacity: .85; }
.hero h1 { margin: .15rem 0 .35rem; padding: 0; font-size: 2.1rem; line-height: 1.15; color: #fff; }
.hero p { margin: 0 0 .8rem; font-size: 1.02rem; opacity: .95; max-width: 46rem; }
.chip { display: inline-block; margin: 0 .4rem .3rem 0; padding: .18rem .65rem; border-radius: 999px;
        font-size: .8rem; background: rgba(255,255,255,.16); color: #fff; }
.contexto { display: flex; flex-wrap: wrap; gap: .4rem; margin: .2rem 0 .9rem; }
.contexto .chip { background: #eef3fb; color: #1b2430; border: 1px solid #d9e3f2; }
.contexto .chip.aviso { background: #fff6e0; border-color: #f0d9a0; color: #5c4200; }

[data-testid="stMetric"] { min-height: 7.9rem; background: #fff; border: 1px solid #e3e8ef; border-radius: 14px;
                           padding: .85rem 1.05rem; box-shadow: 0 1px 2px rgba(20,40,80,.04); }
[data-testid="stMetricLabel"] p { font-size: .82rem; color: #4d5b6e; text-transform: uppercase;
                                  letter-spacing: .04em; }
[data-testid="stMetricValue"] { font-size: 1.85rem; font-weight: 650; }

.cartao { min-height: 6.9rem; background: #fff; border: 1px solid #e3e8ef; border-left: 5px solid #8c98a8; border-radius: 14px;
          padding: .8rem 1.05rem; height: 100%; box-shadow: 0 1px 2px rgba(20,40,80,.04); }
.cartao.alta { border-left-color: #257de0; } .cartao.queda { border-left-color: #ec4647; }
.cartao .titulo { font-size: .78rem; text-transform: uppercase; letter-spacing: .05em; color: #4d5b6e; }
.cartao .valor { font-size: 1.05rem; font-weight: 650; margin: .2rem 0 .1rem; color: #1b2430; line-height: 1.3; }
.cartao .detalhe { font-size: .9rem; color: #4d5b6e; }

button[data-baseweb="tab"] { font-size: 1rem; padding: .6rem 1rem; }
[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; }
.secao-titulo { font-size: 1.15rem; font-weight: 650; margin: 0 0 .1rem; color: #1b2430; }
.secao-sub { font-size: .92rem; color: #4d5b6e; margin: 0 0 .6rem; }
</style>
"""


# --- acesso aos dados (com cache) -----------------------------------------------------------


@st.cache_resource
def _conexao(db: str) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(db, read_only=True)


def _cur(db: str) -> duckdb.DuckDBPyConnection:
    return _conexao(db).cursor()  # um cursor por chamada: o Streamlit roda em várias threads


@st.cache_data(show_spinner=False)
def meses(db: str, fluxo: str) -> dict[int, int]:
    return consultas.meses_disponiveis(_cur(db), fluxo)


@st.cache_data(show_spinner=False)
def ufs(db: str) -> list[dict]:
    return consultas.ufs_disponiveis(_cur(db))


@st.cache_data(show_spinner=False)
def total(db: str, fluxo: str, ano: int, ini: int, fim: int, uf: str | None) -> int:
    return consultas.total_periodo(_cur(db), fluxo, ano, ini, fim, uf)


@st.cache_data(show_spinner="Consultando...")
def crescimento(db, fluxo, base, comp, ini, fim, uf, min_fob, limite, ordem) -> pd.DataFrame:
    linhas = consultas.crescimento_ncm(
        _cur(db), fluxo, base, comp, ini, fim, uf=uf, min_fob_base=min_fob, limite=limite,
        ordem=ordem,
    )
    return pd.DataFrame(linhas)


@st.cache_data(show_spinner="Consultando...")
def modal(db, fluxo, ano, ini, fim, uf, ncm) -> pd.DataFrame:
    return pd.DataFrame(consultas.divisao_modal(_cur(db), fluxo, ano, ini, fim, uf, ncm))


@st.cache_data(show_spinner="Consultando...")
def paises(db, fluxo, ncm, ano, ini, fim, uf, limite) -> pd.DataFrame:
    return pd.DataFrame(
        consultas.principais_paises(_cur(db), fluxo, ncm, ano, ini, fim, uf, limite)
    )


@st.cache_data(show_spinner="Consultando...")
def mensal(db, fluxo, anos: tuple[int, ...], uf, ncm) -> pd.DataFrame:
    return pd.DataFrame(consultas.serie_mensal(_cur(db), fluxo, list(anos), uf, ncm))


# --- gráficos ---------------------------------------------------------------------------------


def _eixo_y(ordem: list[str]) -> alt.Y:
    return alt.Y(
        "rotulo:N", sort=ordem, title=None,
        axis=alt.Axis(labelLimit=420, ticks=False, domain=False, labelPadding=8),
    )


def _eixo_x(titulo: str) -> alt.X:
    return alt.X(
        "valor_mi:Q", title=titulo,
        axis=alt.Axis(labelExpr=EXPR_MILHAR, gridColor=CINZA_GRADE, domain=False, ticks=False),
    )


def _configurar(grafico: alt.Chart | alt.LayerChart, altura: int) -> alt.Chart:
    return grafico.properties(height=altura).configure_view(stroke=None).configure_axis(
        labelFontSize=12, titleFontSize=12, titleFontWeight="normal"
    )


def grafico_crescimento(df: pd.DataFrame) -> alt.Chart:
    d = df.copy()
    d["rotulo"] = [rotulo_ncm(n, t) for n, t in zip(d["ncm"], d["descricao"])]
    d["valor_mi"] = d["variacao_abs"] / 1e6
    d["sentido"] = ["Alta" if v >= 0 else "Queda" for v in d["variacao_abs"]]
    d["texto"] = [usd_compacto(v) for v in d["variacao_abs"]]
    d["base_txt"] = [usd_compacto(v) for v in d["fob_base"]]
    d["comp_txt"] = [usd_compacto(v) for v in d["fob_comp"]]
    d["pct_txt"] = [variacao_pct(v) for v in d["variacao_pct"]]
    ordem = list(d["rotulo"])

    base = alt.Chart(d).encode(y=_eixo_y(ordem), x=_eixo_x("Variação do valor FOB (US$ milhões)"))
    barras = base.mark_bar(size=16, cornerRadiusEnd=4).encode(
        color=alt.Color(
            "sentido:N",
            scale=alt.Scale(domain=["Alta", "Queda"], range=[AZUL, VERMELHO]),
            legend=alt.Legend(title=None, orient="top", values=[x for x in ("Alta", "Queda") if x in set(d["sentido"])]),
        ),
        tooltip=[
            alt.Tooltip("descricao:N", title="Produto"),
            alt.Tooltip("ncm:N", title="NCM"),
            alt.Tooltip("base_txt:N", title="Ano-base"),
            alt.Tooltip("comp_txt:N", title="Ano de comparação"),
            alt.Tooltip("texto:N", title="Variação"),
            alt.Tooltip("pct_txt:N", title="Variação %"),
        ],
    )
    rotulo_alta = base.transform_filter("datum.valor_mi >= 0").mark_text(
        align="left", dx=5, fontSize=12
    ).encode(text="texto:N")
    rotulo_queda = base.transform_filter("datum.valor_mi < 0").mark_text(
        align="right", dx=-5, fontSize=12
    ).encode(text="texto:N")
    return _configurar(barras + rotulo_alta + rotulo_queda, 30 * len(d) + 40)


def grafico_modal(df: pd.DataFrame) -> alt.Chart:
    d = df[(df["pct_fob"].fillna(0) >= 0.5) | (df["pct_kg"].fillna(0) >= 0.5)].copy()
    d = d.assign(rotulo=[nome_via(v) for v in d["via"]])
    longo = pd.concat(
        [
            d.assign(medida="% do valor (FOB)", valor=d["pct_fob"]),
            d.assign(medida="% do peso", valor=d["pct_kg"]),
        ]
    ).fillna({"valor": 0})
    longo["texto"] = [percentual(v) for v in longo["valor"]]
    ordem = list(d["rotulo"])

    base = alt.Chart(longo).encode(
        y=_eixo_y(ordem),
        yOffset=alt.YOffset("medida:N", sort=["% do valor (FOB)", "% do peso"]),
        x=alt.X(
            "valor:Q", title="Participação (%)",
            axis=alt.Axis(gridColor=CINZA_GRADE, domain=False, ticks=False),
        ),
    )
    barras = base.mark_bar(size=11, cornerRadiusEnd=3).encode(
        color=alt.Color(
            "medida:N",
            scale=alt.Scale(domain=["% do valor (FOB)", "% do peso"], range=[AZUL, LARANJA]),
            legend=alt.Legend(title=None, orient="top"),
        ),
        tooltip=[alt.Tooltip("rotulo:N", title="Via"), alt.Tooltip("medida:N", title="Medida"),
                 alt.Tooltip("texto:N", title="Participação")],
    )
    textos = base.mark_text(align="left", dx=4, fontSize=11).encode(text="texto:N")
    return _configurar(barras + textos, 52 * len(d) + 50)


def grafico_paises(df: pd.DataFrame) -> alt.Chart:
    d = df.copy().rename(columns={"pais": "rotulo"})
    d["valor_mi"] = d["fob"] / 1e6
    d["texto"] = [f"{usd_compacto(f)} · {percentual(p)}" for f, p in zip(d["fob"], d["pct_fob"])]
    ordem = list(d["rotulo"])
    base = alt.Chart(d).encode(y=_eixo_y(ordem), x=_eixo_x("Valor FOB (US$ milhões)"))
    barras = base.mark_bar(size=16, cornerRadiusEnd=4, color=AZUL).encode(
        tooltip=[alt.Tooltip("rotulo:N", title="País"), alt.Tooltip("texto:N", title="Valor · parte")]
    )
    textos = base.mark_text(align="left", dx=5, fontSize=12).encode(text="texto:N")
    return _configurar(barras + textos, 30 * len(d) + 40)


def grafico_mensal(df: pd.DataFrame, todos_os_anos: list[int]) -> alt.Chart:
    d = df.copy()
    d["mes_nome"] = [MESES[m - 1] for m in d["mes"]]
    d["valor_mi"] = d["fob"] / 1e6
    d["texto"] = [usd_compacto(v) for v in d["fob"]]
    d["ano_txt"] = d["ano"].astype(str)
    # A cor segue o ano (não a posição na seleção): filtrar anos não repinta os que ficam.
    # O ano mais recente pega o 1º tom (azul), o anterior o 2º (laranja), e assim por diante,
    # então a comparação padrão (os dois últimos anos) usa o par de maior contraste.
    recentes_primeiro = sorted(todos_os_anos, reverse=True)
    dominio = [str(a) for a in recentes_primeiro]
    cores = [CORES_ANOS[i] if i < len(CORES_ANOS) else "#8c8c8c" for i in range(len(dominio))]
    na_legenda = sorted(d["ano_txt"].unique())
    base = alt.Chart(d).encode(
        x=alt.X("mes_nome:N", sort=MESES, title=None, axis=alt.Axis(labelAngle=0, ticks=False)),
        y=alt.Y(
            "valor_mi:Q", title="Valor FOB (US$ milhões)",
            axis=alt.Axis(labelExpr=EXPR_MILHAR, gridColor=CINZA_GRADE, domain=False, ticks=False),
        ),
        color=alt.Color(
            "ano_txt:N", scale=alt.Scale(domain=dominio, range=cores),
            legend=alt.Legend(title=None, orient="top", values=na_legenda),
        ),
        tooltip=[alt.Tooltip("ano_txt:N", title="Ano"), alt.Tooltip("mes_nome:N", title="Mês"),
                 alt.Tooltip("texto:N", title="Valor FOB")],
    )
    return _configurar(base.mark_line(strokeWidth=2) + base.mark_point(size=70, opacity=0), 360)


# --- tabelas de apoio (visão em tabela de cada gráfico) -------------------------------------


def tabela_crescimento(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "NCM": df["ncm"], "Produto": df["descricao"],
        "FOB ano-base (US$)": [inteiro(v) for v in df["fob_base"]],
        "FOB comparação (US$)": [inteiro(v) for v in df["fob_comp"]],
        "Variação (US$)": [inteiro(v) for v in df["variacao_abs"]],
        "Variação %": [variacao_pct(v) for v in df["variacao_pct"]],
    })


def tabela_modal(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "Via": [nome_via(v) for v in df["via"]], "FOB (US$)": [inteiro(v) for v in df["fob"]],
        "Peso (kg)": [inteiro(v) for v in df["kg"]],
        "% do valor": [percentual(v) for v in df["pct_fob"]],
        "% do peso": [percentual(v) for v in df["pct_kg"]],
    })


def tabela_paises(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "País": df["pais"], "FOB (US$)": [inteiro(v) for v in df["fob"]],
        "Peso (kg)": [inteiro(v) for v in df["kg"]], "% do valor": [percentual(v) for v in df["pct_fob"]],
    })


def tabela_mensal(df: pd.DataFrame) -> pd.DataFrame:
    p = df.pivot(index="mes", columns="ano", values="fob").reindex(range(1, 13))
    p.index = MESES
    return p.apply(lambda col: [inteiro(v) if pd.notna(v) else "—" for v in col]).rename_axis("Mês")


# --- tela -------------------------------------------------------------------------------------


def _so_digitos(texto: str) -> str | None:
    texto = texto.strip()
    return texto if texto.isdigit() else None


def _secao(titulo: str, subtitulo: str) -> None:
    st.markdown(
        f'<div class="secao-titulo">{html.escape(titulo)}</div>'
        f'<div class="secao-sub">{html.escape(subtitulo)}</div>',
        unsafe_allow_html=True,
    )


def _cobertura(por_ano: dict[int, int]) -> str:
    primeiro, ultimo = min(por_ano), max(por_ano)
    return f"Dados de jan/{primeiro} a {MESES[por_ano[ultimo] - 1].lower()}/{ultimo}"


def main() -> None:
    st.set_page_config(page_title="Comex Analyzer", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    db = os.environ.get("COMEX_DB", str(RAIZ / "dados" / "comex.duckdb"))

    if not Path(db).exists():
        st.error(f"Banco não encontrado em {db}. Baixe os arquivos e rode `comex carregar` (veja o README).")
        st.stop()

    # ---- filtros
    with st.sidebar:
        st.header("Filtros")
        fluxo = st.radio("Fluxo", list(FLUXOS), format_func=FLUXOS.get, horizontal=True)
        por_ano = meses(db, fluxo)
        anos = sorted(por_ano, reverse=True)
        if len(anos) < 2:
            st.warning("É preciso ter pelo menos dois anos carregados para comparar.")
            st.stop()
        ano_comp = st.selectbox("Ano de comparação", anos, index=0)
        ano_base = st.selectbox("Ano-base", anos, index=1)
        lista_ufs = ufs(db)
        sigla = st.selectbox(
            "UF do produto", [None] + [u["sigla"] for u in lista_ufs],
            format_func=lambda s: "Todas as UFs" if s is None else
            f"{s} · {next(u['nome'] for u in lista_ufs if u['sigla'] == s)}",
        )
        comum = st.checkbox("Comparar só os meses presentes nos dois anos", value=True,
                            help="Evita comparar um ano fechado com um ano incompleto.")
        if comum and ano_base != ano_comp:
            ini, fim = consultas.periodo_comparavel(_cur(db), fluxo, ano_base, ano_comp)
        else:
            ini, fim = st.slider("Meses", 1, 12, (1, 12))
        min_fob = st.number_input("FOB mínimo no ano-base (US$ mil)", 0, 10_000_000, 100, 100) * 1000
        limite = st.slider("Itens nos rankings", 5, 25, 10)
        st.caption("O FOB mínimo esconde NCMs que quase não existiam no ano-base (evita +50.000%).")

    # ---- cabeçalho
    st.markdown(
        '<div class="hero"><div class="kicker">Comex Stat · MDIC</div><h1>Comex Analyzer</h1>'
        "<p>Para onde o Brasil vende e de onde compra: o que está crescendo, por qual via "
        "e com quais países.</p>"
        f'<span class="chip">{_cobertura(por_ano)}</span>'
        '<span class="chip">US$ FOB correntes</span><span class="chip">Fonte: dados abertos do MDIC</span></div>',
        unsafe_allow_html=True,
    )

    if ano_base == ano_comp:
        st.warning("Escolha dois anos diferentes para comparar.")
        st.stop()

    nome_uf = "Todas as UFs" if sigla is None else sigla
    incompletos = [a for a in (ano_base, ano_comp) if por_ano[a] < 12]
    chips = (
        f'<span class="chip">{FLUXOS[fluxo]}</span><span class="chip">{nome_uf}</span>'
        f'<span class="chip">Período comparado: {MESES[ini - 1]} a {MESES[fim - 1]}</span>'
    )
    if incompletos:
        chips += (f'<span class="chip aviso">Ano incompleto nos dados: '
                  f'{", ".join(map(str, incompletos))}</span>')
    st.markdown(f'<div class="contexto">{chips}</div>', unsafe_allow_html=True)

    # ---- números principais
    v_base = total(db, fluxo, ano_base, ini, fim, sigla)
    v_comp = total(db, fluxo, ano_comp, ini, fim, sigla)
    delta = None if v_base == 0 else 100 * (v_comp - v_base) / v_base
    c1, c2, c3 = st.columns(3)
    c1.metric(f"{FLUXOS[fluxo]} {ano_base}", usd_compacto(v_base))
    c2.metric(f"{FLUXOS[fluxo]} {ano_comp}", usd_compacto(v_comp),
              None if delta is None else variacao_pct(delta))
    c3.metric("Variação", usd_compacto(v_comp - v_base))

    # ---- destaques: o que mudou mais, em uma frase cada
    alta = crescimento(db, fluxo, ano_base, ano_comp, ini, fim, sigla, min_fob, 1, "alta")
    queda = crescimento(db, fluxo, ano_base, ano_comp, ini, fim, sigla, min_fob, 1, "queda")
    via = modal(db, fluxo, ano_comp, ini, fim, sigla, None)
    d1, d2, d3 = st.columns(3)
    if not alta.empty and alta.iloc[0]["variacao_abs"] > 0:
        a = alta.iloc[0]
        d1.markdown(cartao_html("alta", "Maior alta", a["descricao"],
                            f"{usd_compacto(a['variacao_abs'])} ({variacao_pct(a['variacao_pct'])}) · NCM {a['ncm']}"),
                    unsafe_allow_html=True)
    if not queda.empty and queda.iloc[0]["variacao_abs"] < 0:
        q = queda.iloc[0]
        d2.markdown(cartao_html("queda", "Maior queda", q["descricao"],
                            f"{usd_compacto(q['variacao_abs'])} ({variacao_pct(q['variacao_pct'])}) · NCM {q['ncm']}"),
                    unsafe_allow_html=True)
    if not via.empty:
        v = via.iloc[0]
        d3.markdown(cartao_html("neutro", f"Via dominante em {ano_comp}", nome_via(v["via"]),
                            f"{percentual(v['pct_fob'])} do valor · {percentual(v['pct_kg'])} do peso"),
                    unsafe_allow_html=True)

    st.write("")
    aba_cresc, aba_modal, aba_paises, aba_mensal = st.tabs(
        ["Crescimento por NCM", "Modal de transporte", "Países", "Evolução mensal"]
    )

    # ---- crescimento
    with aba_cresc, st.container(border=True):
        _secao("Quem mais mudou", f"Variação do valor FOB de {ano_base} para {ano_comp}, "
                                  f"{MESES[ini - 1]} a {MESES[fim - 1]}, por produto (NCM).")
        ordem = st.radio("Mostrar", ["alta", "queda"], horizontal=True,
                         format_func={"alta": "Maiores altas", "queda": "Maiores quedas"}.get)
        df = crescimento(db, fluxo, ano_base, ano_comp, ini, fim, sigla, min_fob, limite, ordem)
        if df.empty:
            st.info("Nenhum NCM atende aos filtros. Tente reduzir o FOB mínimo.")
        else:
            st.altair_chart(grafico_crescimento(df), width="stretch")
            with st.expander("Ver tabela"):
                st.dataframe(tabela_crescimento(df), hide_index=True, width="stretch")

    # ---- modal
    with aba_modal, st.container(border=True):
        _secao("Como a carga viaja", f"Participação de cada via de transporte em {ano_comp}, "
                                     f"{MESES[ini - 1]} a {MESES[fim - 1]}. O avião costuma ter "
                                     "muito valor e pouco peso; o navio, o contrário.")
        prefixo_modal = st.text_input("Filtrar por NCM (ou prefixo, só dígitos)", key="ncm_modal",
                                      placeholder="ex.: 8517 ou 12019000")
        ncm_modal = _so_digitos(prefixo_modal) if prefixo_modal else None
        if prefixo_modal and ncm_modal is None:
            st.error("Use só dígitos no NCM.")
        else:
            df = modal(db, fluxo, ano_comp, ini, fim, sigla, ncm_modal)
            if df.empty:
                st.info("Sem movimento para esse filtro.")
            else:
                st.altair_chart(grafico_modal(df), width="stretch")
                st.caption("Vias abaixo de 0,5% do valor e do peso aparecem só na tabela.")
                with st.expander("Ver tabela"):
                    st.dataframe(tabela_modal(df), hide_index=True, width="stretch")

    # ---- países
    with aba_paises, st.container(border=True):
        _secao("Com quem", "Principais países de " + ("destino" if fluxo == "EXP" else "origem")
               + f" de um produto em {ano_comp}.")
        topo = crescimento(db, fluxo, ano_base, ano_comp, ini, fim, sigla, min_fob, 25, "alta")
        opcoes = {} if topo.empty else {
            rotulo_ncm(n, t, 60): n for n, t in zip(topo["ncm"], topo["descricao"])
        }
        escolha = st.selectbox("Escolher entre os NCMs que mais cresceram", ["—"] + list(opcoes))
        digitado = st.text_input("Ou digite um NCM (ou prefixo, só dígitos)", key="ncm_paises",
                                 placeholder="ex.: 1201 (soja) ou 8517 (telecom)")
        ncm = _so_digitos(digitado) if digitado else opcoes.get(escolha)
        if digitado and ncm is None:
            st.error("Use só dígitos no NCM.")
        elif ncm is None:
            st.info("Escolha um NCM acima para ver os principais países.")
        else:
            df = paises(db, fluxo, ncm, ano_comp, ini, fim, sigla, limite)
            if df.empty:
                st.info("Sem movimento para esse NCM.")
            else:
                st.markdown(f"**NCM {ncm}\\***, {ano_comp}, {MESES[ini - 1]} a {MESES[fim - 1]}")
                st.altair_chart(grafico_paises(df), width="stretch")
                with st.expander("Ver tabela"):
                    st.dataframe(tabela_paises(df), hide_index=True, width="stretch")

    # ---- evolução mensal
    with aba_mensal, st.container(border=True):
        _secao("Mês a mês", "Valor FOB mensal. Anos incompletos terminam no último mês publicado.")
        padrao = sorted({ano_base, ano_comp})
        escolhidos = st.multiselect("Anos", sorted(anos), default=padrao)
        prefixo_mes = st.text_input("Filtrar por NCM (ou prefixo, só dígitos)", key="ncm_mensal",
                                    placeholder="ex.: 1201")
        ncm_mes = _so_digitos(prefixo_mes) if prefixo_mes else None
        if prefixo_mes and ncm_mes is None:
            st.error("Use só dígitos no NCM.")
        elif not escolhidos:
            st.info("Escolha ao menos um ano.")
        else:
            df = mensal(db, fluxo, tuple(escolhidos), sigla, ncm_mes)
            if df.empty:
                st.info("Sem movimento para esse filtro.")
            else:
                st.altair_chart(grafico_mensal(df, anos), width="stretch")
                with st.expander("Ver tabela (US$ FOB)"):
                    st.dataframe(tabela_mensal(df), width="stretch")

    # ---- rodapé
    with st.expander("Sobre os dados e as limitações"):
        st.markdown(
            "- **Fonte:** estatísticas de comércio exterior em dados abertos, "
            "Ministério do Desenvolvimento, Indústria, Comércio e Serviços (MDIC).\n"
            "- **Valor FOB em US$ correntes:** uma alta pode ser preço (commodities) e não volume.\n"
            "- **UF do produto,** não a do porto de embarque ou desembarque.\n"
            "- **Crescimento do mercado não é lista de clientes:** serve para escolher onde "
            "prospectar, não para identificar contas.\n"
            "- Os dados podem ser revisados pelo MDIC; recarregue com `comex carregar`.\n\n"
            f"Código aberto: [{REPOSITORIO.removeprefix('https://')}]({REPOSITORIO})"
        )


main()
