"""Painel Streamlit do Comex Analyzer.

Rode a partir da raiz do projeto:

    streamlit run src/comex/painel.py

O banco padrão é ``dados/comex.duckdb`` (gerado por ``comex carregar``); a variável de ambiente
``COMEX_DB`` aponta para outro. Os cálculos ficam em ``comex.consultas``; este arquivo só
escolhe filtros e desenha.
"""

from __future__ import annotations

import os
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

from comex import consultas
from comex.formato import MESES, inteiro, percentual, rotulo_ncm, usd_compacto, variacao_pct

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
            legend=alt.Legend(title=None, orient="top"),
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
    d = d.rename(columns={"via": "rotulo"})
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
        "Via": df["via"], "FOB (US$)": [inteiro(v) for v in df["fob"]],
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


def main() -> None:
    st.set_page_config(page_title="Comex Analyzer", layout="wide")
    db = os.environ.get("COMEX_DB", str(RAIZ / "dados" / "comex.duckdb"))
    st.title("Comex Analyzer")
    st.caption("Exportações e importações brasileiras, dados abertos do Comex Stat (MDIC).")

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

    if ano_base == ano_comp:
        st.warning("Escolha dois anos diferentes para comparar.")
        st.stop()

    incompletos = [a for a in (ano_base, ano_comp) if por_ano[a] < 12]
    st.info(
        f"Período comparado: {MESES[ini - 1]} a {MESES[fim - 1]}."
        + (f" Ano(s) incompleto(s) nos dados: {', '.join(map(str, incompletos))}." if incompletos else "")
    )

    # ---- resumo
    v_base = total(db, fluxo, ano_base, ini, fim, sigla)
    v_comp = total(db, fluxo, ano_comp, ini, fim, sigla)
    delta = None if v_base == 0 else 100 * (v_comp - v_base) / v_base
    c1, c2, c3 = st.columns(3)
    c1.metric(f"{FLUXOS[fluxo]} {ano_base}", usd_compacto(v_base))
    c2.metric(f"{FLUXOS[fluxo]} {ano_comp}", usd_compacto(v_comp),
              None if delta is None else variacao_pct(delta))
    c3.metric("Variação", usd_compacto(v_comp - v_base))
    st.caption("Valores em US$ FOB correntes: uma alta pode ser preço, não volume.")

    aba_cresc, aba_modal, aba_paises, aba_mensal = st.tabs(
        ["Crescimento por NCM", "Modal de transporte", "Países", "Evolução mensal"]
    )

    # ---- crescimento
    with aba_cresc:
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
    with aba_modal:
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
                st.markdown(f"**{ano_comp}, {MESES[ini - 1]} a {MESES[fim - 1]}** · "
                            "o avião costuma ter muito valor e pouco peso; o navio, o contrário.")
                st.altair_chart(grafico_modal(df), width="stretch")
                st.caption("Vias abaixo de 0,5% do valor e do peso aparecem só na tabela.")
                with st.expander("Ver tabela"):
                    st.dataframe(tabela_modal(df), hide_index=True, width="stretch")

    # ---- países
    with aba_paises:
        topo = crescimento(db, fluxo, ano_base, ano_comp, ini, fim, sigla, min_fob, 25, "alta")
        opcoes = {} if topo.empty else {
            rotulo_ncm(n, t, 60): n for n, t in zip(topo["ncm"], topo["descricao"])
        }
        escolha = st.selectbox("Escolher entre os NCMs que mais cresceram", ["—"] + list(opcoes))
        digitado = st.text_input("Ou digite um NCM (ou prefixo, só dígitos)", key="ncm_paises")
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
                st.markdown(f"**NCM {ncm}\\***, {ano_comp}, {MESES[ini - 1]} a {MESES[fim - 1]} · "
                            + ("destino" if fluxo == "EXP" else "origem"))
                st.altair_chart(grafico_paises(df), width="stretch")
                with st.expander("Ver tabela"):
                    st.dataframe(tabela_paises(df), hide_index=True, width="stretch")

    # ---- evolução mensal
    with aba_mensal:
        padrao = sorted({ano_base, ano_comp})
        escolhidos = st.multiselect("Anos", sorted(anos), default=padrao)
        prefixo_mes = st.text_input("Filtrar por NCM (ou prefixo, só dígitos)", key="ncm_mensal")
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


main()
