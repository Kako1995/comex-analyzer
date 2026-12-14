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
from streamlit_searchbox import st_searchbox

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
from comex.interacao import opcoes_busca, valor_selecionado

RAIZ = Path(__file__).resolve().parents[2]

# Paleta validada (scripts/validate_palette.js da skill dataviz): 5 séries e alta/queda.
# TEAL passa em todas as verificações (daltonismo ΔE 12 contra o vermelho de "queda").
# O texto da interface usa um teal mais escuro (#0b7f74, contraste 4,9:1 com o branco, ver
# .streamlit/config.toml e o CSS), que não entra nos gráficos porque perde saturação.
TEAL, LARANJA, VIOLETA, AMARELO, MAGENTA, VERMELHO = (
    "#0f9b8e", "#f47230", "#7b5fd6", "#f2a600", "#ee7fac", "#ec4647",
)
CORES_ANOS = [TEAL, LARANJA, VIOLETA, AMARELO, MAGENTA]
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
        background: linear-gradient(135deg, #0a3d44 0%, #0b6b70 55%, #0f9b8e 100%); color: #fff; }
.hero .kicker { font-size: .78rem; letter-spacing: .12em; text-transform: uppercase; opacity: .85; }
.hero h1 { margin: .15rem 0 .35rem; padding: 0; font-size: 2.1rem; line-height: 1.15; color: #fff; }
.hero p { margin: 0 0 .8rem; font-size: 1.02rem; opacity: .95; max-width: 46rem; }
.chip { display: inline-block; margin: 0 .4rem .3rem 0; padding: .18rem .65rem; border-radius: 999px;
        font-size: .8rem; background: rgba(255,255,255,.16); color: #fff; }
.contexto { display: flex; flex-wrap: wrap; gap: .4rem; margin: .2rem 0 .9rem; }
.contexto .chip { background: #ecf6f5; color: #1b2430; border: 1px solid #d3e8e6; }
.contexto .chip.aviso { background: #fff6e0; border-color: #f0d9a0; color: #5c4200; }

[data-testid="stMetric"] { min-height: 7.9rem; background: #fff; border: 1px solid #e3e8ef; border-radius: 14px;
                           padding: .85rem 1.05rem; box-shadow: 0 1px 2px rgba(8,56,60,.04); }
[data-testid="stMetricLabel"] p { font-size: .82rem; color: #4d5b6e; text-transform: uppercase;
                                  letter-spacing: .04em; }
[data-testid="stMetricValue"] { font-size: 1.85rem; font-weight: 650; }

.cartao { min-height: 6.9rem; background: #fff; border: 1px solid #e3e8ef; border-left: 5px solid #8c98a8; border-radius: 14px;
          padding: .8rem 1.05rem; height: 100%; box-shadow: 0 1px 2px rgba(8,56,60,.04); }
.cartao.alta { border-left-color: #0f9b8e; } .cartao.queda { border-left-color: #ec4647; }
.cartao .titulo { font-size: .78rem; text-transform: uppercase; letter-spacing: .05em; color: #4d5b6e; }
.cartao .valor { font-size: 1.05rem; font-weight: 650; margin: .2rem 0 .1rem; color: #1b2430; line-height: 1.3; }
.cartao .detalhe { font-size: .9rem; color: #4d5b6e; }

button[data-baseweb="tab"] { font-size: 1rem; padding: .6rem 1rem; }
[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; }
.secao-titulo { font-size: 1.15rem; font-weight: 650; margin: 0 0 .1rem; color: #1b2430; }
.secao-sub { font-size: .92rem; color: #4d5b6e; margin: 0 0 .6rem; }

.btn-link { width: 100%; padding: .5rem .8rem; border-radius: 10px; border: 1px solid #bfdedb;
            background: #ecf6f5; color: #1b2430; font-size: .9rem; cursor: pointer;
            transition: background .2s, transform .15s, box-shadow .2s; }
.btn-link:hover { background: #dcefed; box-shadow: 0 4px 12px rgba(8,56,60,.12); transform: translateY(-1px); }
.btn-link:active { transform: translateY(0); }
.btn-link.ok { background: #e3f6ef; border-color: #9fdcc5; }

/* Movimento: só para quem não pediu menos movimento ao sistema. */
@media (prefers-reduced-motion: no-preference) {
  @keyframes subir { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
  @keyframes revelar { from { clip-path: inset(0 100% 0 0); } to { clip-path: inset(0 0 0 0); } }
  @keyframes fluir { 0%, 100% { background-position: 0% 50%; } 50% { background-position: 100% 50%; } }
  @keyframes brilho { from { transform: translateX(-130%); } to { transform: translateX(330%); } }

  .hero { position: relative; overflow: hidden; background-size: 220% 220%;
          animation: subir .6s ease-out backwards, fluir 16s ease-in-out infinite; }
  .hero::after { content: ""; position: absolute; top: 0; bottom: 0; left: 0; width: 28%; pointer-events: none;
                 background: linear-gradient(100deg, transparent, rgba(255,255,255,.16), transparent);
                 animation: brilho 6s ease-in-out 1.2s infinite; }
  .chip { animation: subir .5s ease-out .2s backwards; }

  [data-testid="stMetric"], .cartao {
    animation: subir .55s cubic-bezier(.2,.7,.2,1) backwards;
    transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease; }
  [data-testid="stColumn"]:nth-child(2) > div [data-testid="stMetric"],
  [data-testid="stColumn"]:nth-child(2) .cartao { animation-delay: .09s; }
  [data-testid="stColumn"]:nth-child(3) > div [data-testid="stMetric"],
  [data-testid="stColumn"]:nth-child(3) .cartao { animation-delay: .18s; }
  [data-testid="stMetric"]:hover, .cartao:hover {
    transform: translateY(-3px); box-shadow: 0 10px 24px rgba(8,56,60,.13); }
  [data-testid="stMetric"]:hover { border-color: #b6d6d2; }

  [data-testid="stVegaLiteChart"] { animation: revelar .9s cubic-bezier(.3,.6,.2,1) backwards; }
  [data-baseweb="tab-panel"] { animation: subir .35s ease-out backwards; }
  button[data-baseweb="tab"] { transition: color .2s ease, background .2s ease; }
  button[data-baseweb="tab"]:hover { background: #ecf6f5; border-radius: 8px 8px 0 0; }
  [data-testid="stExpander"] { transition: box-shadow .2s ease; }
  [data-testid="stExpander"]:hover { box-shadow: 0 4px 14px rgba(8,56,60,.08); }
}
</style>
"""

# Comportamento no navegador: números que contam até o valor e o botão de copiar link.
# É código nosso (nenhum dado de usuário entra aqui); roda uma vez por página.
JS = """
<script>
(function () {
  if (window.__comexPainel) return;
  window.__comexPainel = true;
  const reduz = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const NUMERO = /\\d{1,3}(?:\\.\\d{3})*(?:,\\d+)?|\\d+(?:,\\d+)?/;

  function folhaDeTexto(el) {
    const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let achada = null, n;
    while ((n = w.nextNode())) { if (n.nodeValue.trim()) achada = n; }
    return achada;
  }

  function animar(no) {
    const texto = no.nodeValue, m = texto.match(NUMERO);
    no.__alvo = texto;
    if (!m || reduz) return;
    const casas = m[0].includes(",") ? m[0].split(",")[1].length : 0;
    const alvo = parseFloat(m[0].replace(/\\./g, "").replace(",", "."));
    if (!isFinite(alvo) || alvo === 0) return;
    const antes = texto.slice(0, m.index), depois = texto.slice(m.index + m[0].length);
    const fmt = (v) => v.toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
    const inicio = performance.now(), dur = 950;
    no.__animando = true;
    (function quadro(agora) {
      const t = Math.min(1, (agora - inicio) / dur), suave = 1 - Math.pow(1 - t, 3);
      no.nodeValue = t < 1 ? antes + fmt(alvo * suave) + depois : texto;
      if (t < 1) requestAnimationFrame(quadro); else no.__animando = false;
    })(inicio);
  }

  let agendado = false;
  function varrer() {
    agendado = false;
    document.querySelectorAll('[data-testid="stMetricValue"]').forEach((el) => {
      const no = folhaDeTexto(el);
      if (!no || no.__animando || no.__alvo === no.nodeValue) return;
      animar(no);
    });
  }
  new MutationObserver(() => {
    if (!agendado) { agendado = true; requestAnimationFrame(varrer); }
  }).observe(document.body, { childList: true, subtree: true, characterData: true });
  varrer();

  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-copiar-link]");
    if (!b) return;
    // Cópia síncrona dentro do clique: não depende de permissão da área de transferência.
    const campo = document.createElement("textarea");
    campo.value = window.location.href;
    campo.setAttribute("readonly", "");
    campo.style.cssText = "position:fixed;top:0;left:0;opacity:0;";
    document.body.appendChild(campo);
    campo.select();
    let copiou = false;
    try { copiou = document.execCommand("copy"); } catch (_) { copiou = false; }
    campo.remove();
    const original = b.dataset.rotulo || b.textContent;
    b.dataset.rotulo = original;
    b.textContent = copiou ? "Link copiado!" : "Copie o endereço na barra do navegador";
    b.classList.toggle("ok", copiou);
    setTimeout(() => { b.textContent = original; b.classList.remove("ok"); }, 2200);
  });
})();
</script>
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


@st.cache_data(show_spinner=False)
def buscar(db: str, texto: str, limite: int) -> list[dict]:
    return consultas.buscar_ncm(_cur(db), texto, limite)


@st.cache_data(show_spinner="Consultando...")
def ranking_uf(db, fluxo, base, comp, ini, fim, ncm) -> pd.DataFrame:
    return pd.DataFrame(consultas.ranking_ufs(_cur(db), fluxo, base, comp, ini, fim, ncm))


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
    clique = alt.selection_point(name="ncm_sel", fields=["ncm"])  # clicar abre a ficha
    sobre = alt.selection_point(name="ncm_hover", on="pointerover", fields=["ncm"], empty=False, clear="pointerout")
    barras = base.mark_bar(size=16, cornerRadiusEnd=4, cursor="pointer").encode(
        opacity=alt.condition(clique, alt.value(1.0), alt.value(0.45)),
        stroke=alt.condition(sobre, alt.value("#1b2430"), alt.value(None)),
        strokeWidth=alt.condition(sobre, alt.value(1.6), alt.value(0)),
        color=alt.Color(
            "sentido:N",
            scale=alt.Scale(domain=["Alta", "Queda"], range=[TEAL, VERMELHO]),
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
    ).add_params(clique, sobre)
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
            scale=alt.Scale(domain=["% do valor (FOB)", "% do peso"], range=[TEAL, LARANJA]),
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
    barras = base.mark_bar(size=16, cornerRadiusEnd=4, color=TEAL).encode(
        tooltip=[alt.Tooltip("rotulo:N", title="País"), alt.Tooltip("texto:N", title="Valor · parte")]
    )
    textos = base.mark_text(align="left", dx=5, fontSize=12).encode(text="texto:N")
    return _configurar(barras + textos, 30 * len(d) + 40)


def grafico_uf(df: pd.DataFrame, ativa: str | None, limite: int = 15) -> alt.Chart:
    """Barras por UF. Clicar numa UF filtra o painel; a UF ativa fica em teal, as outras em cinza."""
    d = df.head(limite).copy()
    if ativa and ativa not in set(d["uf"]) and ativa in set(df["uf"]):
        d = pd.concat([d, df[df["uf"] == ativa]])  # a UF filtrada sempre aparece
    d["rotulo"] = [f"{u} · {n}" for u, n in zip(d["uf"], d["nome"])]
    d["valor_mi"] = d["fob_comp"] / 1e6
    d["texto"] = [f"{usd_compacto(f)} · {percentual(p)}" for f, p in zip(d["fob_comp"], d["participacao_pct"])]
    d["base_txt"] = [usd_compacto(v) for v in d["fob_base"]]
    d["comp_txt"] = [usd_compacto(v) for v in d["fob_comp"]]
    d["pct_txt"] = [variacao_pct(v) for v in d["variacao_pct"]]
    d["estado"] = ["Filtro atual" if (ativa and u == ativa) else "Outras UFs" for u in d["uf"]]
    ordem = list(d["rotulo"])
    clique = alt.selection_point(name="uf_sel", fields=["uf"])
    sobre = alt.selection_point(name="uf_hover", on="pointerover", fields=["uf"], empty=False, clear="pointerout")
    base = alt.Chart(d).encode(y=_eixo_y(ordem), x=_eixo_x("Valor FOB no ano de comparação (US$ milhões)"))
    barras = base.mark_bar(size=16, cornerRadiusEnd=4, cursor="pointer").encode(
        stroke=alt.condition(sobre, alt.value("#1b2430"), alt.value(None)),
        strokeWidth=alt.condition(sobre, alt.value(1.6), alt.value(0)),
        color=alt.Color(
            "estado:N",
            scale=alt.Scale(domain=["Filtro atual", "Outras UFs"], range=[TEAL, "#a6c9c5"] if ativa else [TEAL, TEAL]),
            legend=alt.Legend(title=None, orient="top") if ativa else None,
        ),
        tooltip=[
            alt.Tooltip("nome:N", title="UF"),
            alt.Tooltip("base_txt:N", title="Ano-base"),
            alt.Tooltip("comp_txt:N", title="Ano de comparação"),
            alt.Tooltip("pct_txt:N", title="Variação %"),
            alt.Tooltip("texto:N", title="Valor · parte do total"),
        ],
    ).add_params(clique, sobre)
    textos = base.mark_text(align="left", dx=5, fontSize=12).encode(text="texto:N")
    return _configurar(barras + textos, 30 * len(d) + 40)


def grafico_mensal(df: pd.DataFrame, todos_os_anos: list[int]) -> alt.Chart:
    d = df.copy()
    d["mes_nome"] = [MESES[m - 1] for m in d["mes"]]
    d["valor_mi"] = d["fob"] / 1e6
    d["texto"] = [usd_compacto(v) for v in d["fob"]]
    d["ano_txt"] = d["ano"].astype(str)
    # A cor segue o ano (não a posição na seleção): filtrar anos não repinta os que ficam.
    # O ano mais recente pega o 1º tom (teal), o anterior o 2º (laranja), e assim por diante,
    # então a comparação padrão (os dois últimos anos) usa o par de maior contraste.
    recentes_primeiro = sorted(todos_os_anos, reverse=True)
    dominio = [str(a) for a in recentes_primeiro]
    cores = [CORES_ANOS[i] if i < len(CORES_ANOS) else "#8c8c8c" for i in range(len(dominio))]
    na_legenda = sorted(d["ano_txt"].unique())
    x = alt.X("mes_nome:N", sort=MESES, title=None, axis=alt.Axis(labelAngle=0, ticks=False))
    base = alt.Chart(d).encode(
        x=x,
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
    # Cursor: ao passar o mouse, destaca o mês mais próximo (linha vertical + pontos dos anos).
    proximo = alt.selection_point(nearest=True, on="pointerover", fields=["mes_nome"], empty=False)
    linhas = base.mark_line(strokeWidth=2)
    sensor = alt.Chart(d).mark_point(opacity=0, size=400).encode(x=x).add_params(proximo)
    regua = alt.Chart(d).mark_rule(color="#b8c2d0", strokeWidth=1).encode(x=x).transform_filter(proximo)
    pontos = base.mark_point(filled=True, size=80).encode(
        opacity=alt.condition(proximo, alt.value(1), alt.value(0))
    )
    return _configurar(alt.layer(linhas, sensor, regua, pontos), 360)


# --- tabelas de apoio (visão em tabela de cada gráfico) -------------------------------------


def tabela_crescimento(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "NCM": df["ncm"], "Produto": df["descricao"],
        "Valor FOB ano-base (US$)": [inteiro(v) for v in df["fob_base"]],
        "Valor FOB comparação (US$)": [inteiro(v) for v in df["fob_comp"]],
        "Variação (US$)": [inteiro(v) for v in df["variacao_abs"]],
        "Variação %": [variacao_pct(v) for v in df["variacao_pct"]],
    })


def tabela_modal(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "Via": [nome_via(v) for v in df["via"]], "Valor FOB (US$)": [inteiro(v) for v in df["fob"]],
        "Peso (kg)": [inteiro(v) for v in df["kg"]],
        "% do valor": [percentual(v) for v in df["pct_fob"]],
        "% do peso": [percentual(v) for v in df["pct_kg"]],
    })


def tabela_paises(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "País": df["pais"], "Valor FOB (US$)": [inteiro(v) for v in df["fob"]],
        "Peso (kg)": [inteiro(v) for v in df["kg"]], "% do valor": [percentual(v) for v in df["pct_fob"]],
    })


def tabela_uf(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "UF": df["uf"], "Nome": df["nome"],
        "Valor FOB ano-base (US$)": [inteiro(v) for v in df["fob_base"]],
        "Valor FOB comparação (US$)": [inteiro(v) for v in df["fob_comp"]],
        "Variação %": [variacao_pct(v) for v in df["variacao_pct"]],
        "Parte do total": [percentual(v) for v in df["participacao_pct"]],
    })


def tabela_mensal(df: pd.DataFrame) -> pd.DataFrame:
    p = df.pivot(index="mes", columns="ano", values="fob").reindex(range(1, 13))
    p.index = MESES
    return p.apply(lambda col: [inteiro(v) if pd.notna(v) else "—" for v in col]).rename_axis("Mês")


# --- tela -------------------------------------------------------------------------------------


LIMITE_BUSCA = 30


def _buscar_produto(db: str, chave: str, dica: str = "Digite o nome (soja, carro, telefone) ou o código (8517)"
                    ) -> tuple[str | None, bool]:
    """Barra única de busca de produto: digita, as sugestões aparecem ali e a escolha vira o texto.

    Devolve ``(ncm, pronto)``. ``ncm`` é o código (ou prefixo de código) escolhido, ou ``None`` se
    nada foi escolhido (sem filtro). ``pronto`` é sempre True: a barra não deixa estado pendente.
    """
    def sugerir(texto: str) -> list[tuple[str, str]]:
        if not texto.strip():
            return []
        return opcoes_busca(texto, buscar(db, texto, LIMITE_BUSCA + 1), LIMITE_BUSCA)

    st.markdown("**Produto** (nome ou código NCM)")
    escolhido = st_searchbox(
        sugerir, placeholder=dica, key=chave, edit_after_submit="option", debounce=200,
        help="Digite parte do nome (soja, automóveis, telefone) ou o começo do código NCM (8517). "
             "A nomenclatura oficial usa termos técnicos; apelidos como “carro” são entendidos.",
    )
    if not escolhido:  # nada escolhido, ou a linha "há mais resultados"
        return None, True
    if len(escolhido) < 8:  # grupo de produtos (prefixo); com 8 dígitos o nome já está na barra
        st.caption(f"Todos os produtos com código iniciado em **{escolhido}**.")
    return escolhido, True


def _secao(titulo: str, subtitulo: str) -> None:
    st.markdown(
        f'<div class="secao-titulo">{html.escape(titulo)}</div>'
        f'<div class="secao-sub">{html.escape(subtitulo)}</div>',
        unsafe_allow_html=True,
    )


def _cobertura(por_ano: dict[int, int]) -> str:
    primeiro, ultimo = min(por_ano), max(por_ano)
    return f"Dados de jan/{primeiro} a {MESES[por_ano[ultimo] - 1].lower()}/{ultimo}"


def _semear_da_url(chave: str, validos: list, converter=str) -> None:
    """Na 1ª abertura, copia ?chave=valor da URL para o filtro, se o valor for válido."""
    if chave in st.session_state:
        return
    bruto = st.query_params.get(chave)
    try:
        valor = converter(bruto) if bruto is not None else None
    except ValueError:
        return
    if valor in validos:
        st.session_state[chave] = valor


def _gravar_na_url(chave: str, valor, padrao=None) -> None:
    """Reflete o filtro na URL (código curto); o valor padrão sai da URL para ela ficar limpa."""
    if valor is None or valor == padrao:
        if chave in st.query_params:
            del st.query_params[chave]
    else:
        st.query_params[chave] = str(valor)


def _ao_clicar_ncm() -> None:
    """Clique numa barra do ranking: abre (ou fecha, se clicar de novo) a ficha do produto."""
    evento = st.session_state.get("grafico_ncm")
    st.session_state["produto"] = valor_selecionado(evento, "ncm_sel", "ncm")


def _ao_clicar_uf() -> None:
    """Clique numa UF: filtra o painel inteiro (clicar de novo na mesma volta para todas)."""
    evento = st.session_state.get("grafico_uf")
    st.session_state["uf"] = valor_selecionado(evento, "uf_sel", "uf")


def _ficha(db: str, fluxo: str, linha: pd.Series, ano_base: int, ano_comp: int,
           ini: int, fim: int, sigla: str | None) -> None:
    """Ficha de um produto: números, evolução mensal, países e vias, tudo do mesmo NCM."""
    ncm = linha["ncm"]
    with st.container(border=True):
        st.markdown(f'<div class="secao-titulo">Ficha do produto · NCM {html.escape(ncm)}</div>'
                    f'<div class="secao-sub">{html.escape(linha["descricao"])}</div>',
                    unsafe_allow_html=True)
        m1, m2, m3 = st.columns(3)
        m1.metric(f"{ano_base}", usd_compacto(linha["fob_base"]))
        m2.metric(f"{ano_comp}", usd_compacto(linha["fob_comp"]), variacao_pct(linha["variacao_pct"]))
        m3.metric("Variação", usd_compacto(linha["variacao_abs"]))
        esquerda, direita = st.columns(2)
        with esquerda:
            st.markdown("**Mês a mês**")
            serie = mensal(db, fluxo, (ano_base, ano_comp), sigla, ncm)
            if serie.empty:
                st.caption("Sem movimento.")
            else:
                st.altair_chart(grafico_mensal(serie, [ano_base, ano_comp]), width="stretch")
        with direita:
            st.markdown("**Principais países de " + ("destino**" if fluxo == "EXP" else "origem**"))
            lista = paises(db, fluxo, ncm, ano_comp, ini, fim, sigla, 6)
            if lista.empty:
                st.caption("Sem movimento.")
            else:
                st.altair_chart(grafico_paises(lista), width="stretch")
        vias = modal(db, fluxo, ano_comp, ini, fim, sigla, ncm)
        if not vias.empty:
            resumo = " · ".join(
                f"{nome_via(v['via'])} {percentual(v['pct_fob'])}"
                for _, v in vias.head(3).iterrows()
            )
            st.caption(f"Vias de transporte ({ano_comp}, % do valor): {resumo}")
        st.caption("Para fechar a ficha, clique de novo na barra ou limpe o seletor acima.")


def main() -> None:
    st.set_page_config(page_title="Comex Analyzer", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    st.html(JS, unsafe_allow_javascript=True)
    db = os.environ.get("COMEX_DB", str(RAIZ / "dados" / "comex.duckdb"))

    if not Path(db).exists():
        st.error(f"Banco não encontrado em {db}. Baixe os arquivos e rode `comex carregar` (veja o README).")
        st.stop()

    # ---- filtros (ligados à URL: o link da barra de endereço reproduz esta visão)
    with st.sidebar:
        st.header("Filtros")
        _semear_da_url("fluxo", list(FLUXOS))
        fluxo = st.segmented_control(
            "Fluxo", list(FLUXOS), default="EXP", required=True, format_func=FLUXOS.get, key="fluxo",
        )
        _gravar_na_url("fluxo", fluxo, "EXP")
        por_ano = meses(db, fluxo)
        anos = sorted(por_ano, reverse=True)
        if len(anos) < 2:
            st.warning("É preciso ter pelo menos dois anos carregados para comparar.")
            st.stop()
        _semear_da_url("comp", anos, int)
        _semear_da_url("base", anos, int)
        for chave in ("comp", "base"):  # trocar o fluxo pode deixar um ano que não existe nele
            if st.session_state.get(chave) not in (None, *anos):
                del st.session_state[chave]
        ano_comp = st.selectbox("Ano de comparação", anos, index=0, key="comp")
        ano_base = st.selectbox("Ano-base", anos, index=1, key="base")
        _gravar_na_url("comp", ano_comp, anos[0])
        _gravar_na_url("base", ano_base, anos[1])
        lista_ufs = ufs(db)
        siglas = [u["sigla"] for u in lista_ufs]
        nomes_uf = {u["sigla"]: u["nome"] for u in lista_ufs}
        # URL curta (?uf=PR): o `bind` automático usaria o texto do rótulo ("PR · Paraná").
        _semear_da_url("uf", siglas)
        sigla = st.selectbox(
            "UF do produto", [None, *siglas], key="uf",
            format_func=lambda s: "Todas as UFs" if s is None else f"{s} · {nomes_uf[s]}",
        )
        _gravar_na_url("uf", sigla)
        comum = st.checkbox("Comparar só os meses presentes nos dois anos", value=True,
                            help="Evita comparar um ano fechado com um ano incompleto.")
        if comum and ano_base != ano_comp:
            ini, fim = consultas.periodo_comparavel(_cur(db), fluxo, ano_base, ano_comp)
        else:
            ini, fim = st.slider("Meses", 1, 12, (1, 12))
        min_fob = st.number_input("Valor FOB mínimo no ano-base (US$ mil)", 0, 10_000_000, 100, 100) * 1000
        limite = st.slider("Itens nos rankings", 5, 25, 10)
        st.caption("O valor FOB mínimo esconde NCMs que quase não existiam no ano-base (evita +50.000%).")
        st.html('<button class="btn-link" data-copiar-link>Copiar link desta visão</button>')

    # ---- cabeçalho
    st.markdown(
        '<div class="hero"><div class="kicker">Comex Stat · MDIC</div><h1>Comex Analyzer</h1>'
        "<p>Para onde o Brasil vende e de onde compra: o que está crescendo, por qual via "
        "e com quais países. Clique nos gráficos para explorar.</p>"
        f'<span class="chip">{_cobertura(por_ano)}</span>'
        '<span class="chip">Valor em US$ FOB correntes</span><span class="chip">Fonte: dados abertos do MDIC</span></div>',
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
    aba_cresc, aba_uf, aba_modal, aba_paises, aba_mensal = st.tabs(
        ["Crescimento por NCM", "Por UF", "Modal de transporte", "Países", "Evolução mensal"]
    )

    # ---- crescimento (clicável) + ficha do produto
    with aba_cresc:
        with st.container(border=True):
            _secao("Quem mais mudou", f"Variação do valor FOB de {ano_base} para {ano_comp}, "
                                      f"{MESES[ini - 1]} a {MESES[fim - 1]}, por produto (NCM). "
                                      "Clique em uma barra para abrir a ficha do produto.")
            ordem = st.segmented_control(
                "Mostrar", ["alta", "queda"], default="alta", required=True, key="ordem",
                format_func={"alta": "Maiores altas", "queda": "Maiores quedas"}.get,
            )
            df = crescimento(db, fluxo, ano_base, ano_comp, ini, fim, sigla, min_fob, limite, ordem)
            if df.empty:
                st.info("Nenhum NCM atende aos filtros. Tente reduzir o valor FOB mínimo.")
            else:
                st.altair_chart(
                    grafico_crescimento(df), width="stretch", key="grafico_ncm",
                    on_select=_ao_clicar_ncm, selection_mode="ncm_sel",
                )
                with st.expander("Ver tabela"):
                    st.dataframe(tabela_crescimento(df), hide_index=True, width="stretch")
                # Alternativa ao clique (teclado, leitor de tela, link compartilhado).
                opcoes = dict(zip(df["ncm"], [rotulo_ncm(n, t, 60) for n, t in zip(df["ncm"], df["descricao"])]))
                # URL curta (?produto=12019000): o `bind` automático usaria o texto do rótulo.
                _semear_da_url("produto", list(opcoes))
                if st.session_state.get("produto") not in (None, *opcoes):
                    st.session_state["produto"] = None  # a ficha aberta saiu do ranking atual
                produto = st.selectbox(
                    "Ficha do produto", [None, *opcoes], key="produto",
                    format_func=lambda n: "Escolha um produto (ou clique numa barra)" if n is None else opcoes[n],
                )
                _gravar_na_url("produto", produto)
        if not df.empty and produto:
            _ficha(db, fluxo, df[df["ncm"] == produto].iloc[0], ano_base, ano_comp, ini, fim, sigla)

    # ---- por UF (clicável: filtra o painel)
    with aba_uf, st.container(border=True):
        _secao("De onde sai e para onde chega", f"Valor FOB por UF em {ano_comp}, "
                                                f"{MESES[ini - 1]} a {MESES[fim - 1]}. "
                                                "Clique em uma UF para filtrar o painel inteiro.")
        ncm_uf = st.session_state.get("produto")
        if ncm_uf:
            st.caption(f"Considerando só o produto NCM {ncm_uf} (da ficha aberta).")
        df_uf = ranking_uf(db, fluxo, ano_base, ano_comp, ini, fim, ncm_uf)
        if df_uf.empty:
            st.info("Sem movimento para esse filtro.")
        else:
            st.altair_chart(
                grafico_uf(df_uf, sigla), width="stretch", key="grafico_uf",
                on_select=_ao_clicar_uf, selection_mode="uf_sel",
            )
            st.caption("As 15 maiores UFs (mais a UF filtrada, se estiver fora delas). "
                       "Clique de novo na UF filtrada para voltar a todas.")
            with st.expander("Ver tabela"):
                st.dataframe(tabela_uf(df_uf), hide_index=True, width="stretch")

    # ---- modal
    with aba_modal, st.container(border=True):
        _secao("Como a carga viaja", f"Participação de cada via de transporte em {ano_comp}, "
                                     f"{MESES[ini - 1]} a {MESES[fim - 1]}. O avião costuma ter "
                                     "muito valor e pouco peso; o navio, o contrário.")
        ncm_modal, pronto = _buscar_produto(db, "busca_modal")
        if pronto:
            df_modal = modal(db, fluxo, ano_comp, ini, fim, sigla, ncm_modal)
            if df_modal.empty:
                st.info("Sem movimento para esse filtro.")
            else:
                st.altair_chart(grafico_modal(df_modal), width="stretch")
                st.caption("Vias abaixo de 0,5% do valor e do peso aparecem só na tabela.")
                with st.expander("Ver tabela"):
                    st.dataframe(tabela_modal(df_modal), hide_index=True, width="stretch")

    # ---- países
    with aba_paises, st.container(border=True):
        _secao("Com quem", "Principais países de " + ("destino" if fluxo == "EXP" else "origem")
               + f" de um produto em {ano_comp}.")
        ncm, pronto = _buscar_produto(db, "busca_paises", "ex.: soja, minério de ferro ou 1201")
        if not pronto:
            pass  # a própria busca já explicou o que falta
        elif ncm is None:
            st.info("Busque um produto pelo nome ou código para ver os principais países.")
        else:
            df_p = paises(db, fluxo, ncm, ano_comp, ini, fim, sigla, limite)
            if df_p.empty:
                st.info("Sem movimento para esse NCM.")
            else:
                marca = "" if len(ncm) == 8 else "\\*"  # asterisco só quando é prefixo (vários produtos)
                st.markdown(f"**NCM {ncm}{marca}**, {ano_comp}, {MESES[ini - 1]} a {MESES[fim - 1]}")
                st.altair_chart(grafico_paises(df_p), width="stretch")
                with st.expander("Ver tabela"):
                    st.dataframe(tabela_paises(df_p), hide_index=True, width="stretch")

    # ---- evolução mensal
    with aba_mensal, st.container(border=True):
        _secao("Mês a mês", "Valor FOB mensal. Passe o mouse para comparar os anos no mesmo mês; "
                            "anos incompletos terminam no último mês publicado.")
        padrao = sorted({ano_base, ano_comp})
        escolhidos = st.multiselect("Anos", sorted(anos), default=padrao)
        ncm_mes, pronto = _buscar_produto(db, "busca_mensal")
        if not pronto:
            pass
        elif not escolhidos:
            st.info("Escolha ao menos um ano.")
        else:
            df_m = mensal(db, fluxo, tuple(escolhidos), sigla, ncm_mes)
            if df_m.empty:
                st.info("Sem movimento para esse filtro.")
            else:
                st.altair_chart(grafico_mensal(df_m, anos), width="stretch")
                with st.expander("Ver tabela (valor FOB em US$)"):
                    st.dataframe(tabela_mensal(df_m), width="stretch")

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
