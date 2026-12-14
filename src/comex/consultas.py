"""Consultas de análise sobre a tabela ``movimentos``.

Todas devolvem uma lista de dicionários. Valores de filtro entram sempre como parâmetros
da consulta, nunca concatenados no SQL.
"""

from __future__ import annotations

import unicodedata

import duckdb

FLUXOS = ("EXP", "IMP")


def _checar_fluxo(fluxo: str) -> str:
    fluxo = fluxo.upper()
    if fluxo not in FLUXOS:
        raise ValueError(f"fluxo deve ser EXP ou IMP, recebi {fluxo!r}")
    return fluxo


def _linhas(cursor: duckdb.DuckDBPyConnection) -> list[dict]:
    colunas = [c[0] for c in cursor.description]
    return [dict(zip(colunas, linha)) for linha in cursor.fetchall()]


def _filtros(uf: str | None, urf: str | None, via: str | None) -> tuple[str, list]:
    sql, params = "", []
    if uf:
        sql += " AND m.uf = ?"
        params.append(uf.upper())
    if urf:
        sql += " AND m.urf = ?"
        params.append(urf)
    if via:
        sql += " AND m.via = ?"
        params.append(via)
    return sql, params


def meses_disponiveis(con: duckdb.DuckDBPyConnection, fluxo: str) -> dict[int, int]:
    """Último mês com dados em cada ano. Um ano com valor < 12 está incompleto."""
    fluxo = _checar_fluxo(fluxo)
    linhas = con.execute(
        "SELECT ano, max(mes) FROM movimentos WHERE fluxo = ? GROUP BY ano ORDER BY ano", [fluxo]
    ).fetchall()
    return {int(ano): int(mes) for ano, mes in linhas}


def periodo_comparavel(
    con: duckdb.DuckDBPyConnection, fluxo: str, ano_base: int, ano_comp: int
) -> tuple[int, int]:
    """Meses (1..N) que existem nos dois anos, para comparar o mesmo período."""
    disponiveis = meses_disponiveis(con, fluxo)
    for ano in (ano_base, ano_comp):
        if ano not in disponiveis:
            raise ValueError(f"Não há dados de {fluxo} para {ano}. Disponíveis: {sorted(disponiveis)}")
    return 1, min(disponiveis[ano_base], disponiveis[ano_comp])


def crescimento_ncm(
    con: duckdb.DuckDBPyConnection,
    fluxo: str,
    ano_base: int,
    ano_comp: int,
    mes_ini: int = 1,
    mes_fim: int = 12,
    uf: str | None = None,
    urf: str | None = None,
    via: str | None = None,
    min_fob_base: int = 100_000,
    limite: int = 20,
    ordem: str = "alta",
) -> list[dict]:
    """NCMs com maior variação absoluta de valor FOB entre dois anos, no mesmo período.

    ``ordem="alta"`` traz os que mais cresceram; ``ordem="queda"`` os que mais caíram.

    ``min_fob_base`` descarta NCMs que quase não existiam no ano-base (evita +50000% sobre US$ 10).
    NCMs sem movimento no ano-base aparecem com ``variacao_pct`` nulo.
    """
    fluxo = _checar_fluxo(fluxo)
    if ordem not in ("alta", "queda"):
        raise ValueError(f"ordem deve ser 'alta' ou 'queda', recebi {ordem!r}")
    sentido = "DESC" if ordem == "alta" else "ASC"
    filtro_sql, filtro_params = _filtros(uf, urf, via)
    cursor = con.execute(
        f"""
        WITH agregado AS (
            SELECT m.ncm,
                   sum(CASE WHEN m.ano = ? THEN m.vl_fob ELSE 0 END) AS fob_base,
                   sum(CASE WHEN m.ano = ? THEN m.vl_fob ELSE 0 END) AS fob_comp
            FROM movimentos m
            WHERE m.fluxo = ? AND m.ano IN (?, ?) AND m.mes BETWEEN ? AND ?{filtro_sql}
            GROUP BY m.ncm
        )
        SELECT a.ncm,
               coalesce(n.no_ncm_por, '(NCM não encontrada na tabela)') AS descricao,
               a.fob_base,
               a.fob_comp,
               a.fob_comp - a.fob_base AS variacao_abs,
               CASE WHEN a.fob_base > 0
                    THEN round(100.0 * (a.fob_comp - a.fob_base) / a.fob_base, 1) END AS variacao_pct
        FROM agregado a
        LEFT JOIN ncm n ON n.co_ncm = a.ncm
        WHERE a.fob_base >= ?
        ORDER BY variacao_abs {sentido}
        LIMIT ?
        """,
        [ano_base, ano_comp, fluxo, ano_base, ano_comp, mes_ini, mes_fim, *filtro_params,
         min_fob_base, limite],
    )
    return _linhas(cursor)


def divisao_modal(
    con: duckdb.DuckDBPyConnection,
    fluxo: str,
    ano: int,
    mes_ini: int = 1,
    mes_fim: int = 12,
    uf: str | None = None,
    ncm: str | None = None,
) -> list[dict]:
    """Participação de cada via de transporte no valor FOB e no peso."""
    fluxo = _checar_fluxo(fluxo)
    filtro_sql, filtro_params = _filtros(uf, None, None)
    if ncm:
        filtro_sql += " AND m.ncm LIKE ?"
        filtro_params.append(f"{ncm}%")
    cursor = con.execute(
        f"""
        WITH por_via AS (
            SELECT m.via, sum(m.vl_fob) AS fob, sum(m.kg_liquido) AS kg
            FROM movimentos m
            WHERE m.fluxo = ? AND m.ano = ? AND m.mes BETWEEN ? AND ?{filtro_sql}
            GROUP BY m.via
        )
        SELECT p.via AS codigo_via,
               coalesce(v.no_via, '(via não encontrada)') AS via,
               p.fob,
               p.kg,
               round(100.0 * p.fob / nullif(sum(p.fob) OVER (), 0), 1) AS pct_fob,
               round(100.0 * p.kg / nullif(sum(p.kg) OVER (), 0), 1) AS pct_kg
        FROM por_via p
        LEFT JOIN via v ON v.co_via = p.via
        ORDER BY p.fob DESC
        """,
        [fluxo, ano, mes_ini, mes_fim, *filtro_params],
    )
    return _linhas(cursor)


def principais_paises(
    con: duckdb.DuckDBPyConnection,
    fluxo: str,
    ncm: str,
    ano: int,
    mes_ini: int = 1,
    mes_fim: int = 12,
    uf: str | None = None,
    limite: int = 10,
) -> list[dict]:
    """Países de destino (EXP) ou origem (IMP) de um NCM (aceita prefixo: 8517, 851762...)."""
    fluxo = _checar_fluxo(fluxo)
    if not ncm.isdigit():
        raise ValueError("ncm deve conter só dígitos (ex.: 85176255 ou o prefixo 8517)")
    filtro_sql, filtro_params = _filtros(uf, None, None)
    cursor = con.execute(
        f"""
        WITH por_pais AS (
            SELECT m.pais, sum(m.vl_fob) AS fob, sum(m.kg_liquido) AS kg
            FROM movimentos m
            WHERE m.fluxo = ? AND m.ano = ? AND m.mes BETWEEN ? AND ?
                  AND m.ncm LIKE ?{filtro_sql}
            GROUP BY m.pais
        )
        SELECT p.pais AS codigo_pais,
               coalesce(c.no_pais, '(país não encontrado)') AS pais,
               p.fob,
               p.kg,
               round(100.0 * p.fob / nullif(sum(p.fob) OVER (), 0), 1) AS pct_fob
        FROM por_pais p
        LEFT JOIN pais c ON c.co_pais = p.pais
        ORDER BY p.fob DESC
        LIMIT ?
        """,
        [fluxo, ano, mes_ini, mes_fim, f"{ncm}%", *filtro_params, limite],
    )
    return _linhas(cursor)


def ufs_disponiveis(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """UFs que aparecem nos dados, com o nome quando a tabela auxiliar o conhece."""
    cursor = con.execute(
        """
        SELECT d.uf AS sigla, coalesce(u.no_uf, d.uf) AS nome
        FROM (SELECT DISTINCT uf FROM movimentos) d
        LEFT JOIN uf u ON u.sg_uf = d.uf
        ORDER BY d.uf
        """
    )
    return _linhas(cursor)


def total_periodo(
    con: duckdb.DuckDBPyConnection,
    fluxo: str,
    ano: int,
    mes_ini: int = 1,
    mes_fim: int = 12,
    uf: str | None = None,
) -> int:
    """Valor FOB total (US$) de um ano em um período, opcionalmente de uma UF."""
    fluxo = _checar_fluxo(fluxo)
    filtro_sql, filtro_params = _filtros(uf, None, None)
    (total,) = con.execute(
        f"""
        SELECT coalesce(sum(m.vl_fob), 0)
        FROM movimentos m
        WHERE m.fluxo = ? AND m.ano = ? AND m.mes BETWEEN ? AND ?{filtro_sql}
        """,
        [fluxo, ano, mes_ini, mes_fim, *filtro_params],
    ).fetchone()
    return int(total)


def serie_mensal(
    con: duckdb.DuckDBPyConnection,
    fluxo: str,
    anos: list[int],
    uf: str | None = None,
    ncm: str | None = None,
) -> list[dict]:
    """Valor FOB (US$) mês a mês, um conjunto de pontos por ano. Meses sem dado não aparecem."""
    fluxo = _checar_fluxo(fluxo)
    if not anos:
        return []
    filtro_sql, filtro_params = _filtros(uf, None, None)
    if ncm:
        if not ncm.isdigit():
            raise ValueError("ncm deve conter só dígitos (ex.: 85176255 ou o prefixo 8517)")
        filtro_sql += " AND m.ncm LIKE ?"
        filtro_params.append(f"{ncm}%")
    marcadores = ", ".join("?" for _ in anos)
    cursor = con.execute(
        f"""
        SELECT m.ano, m.mes, sum(m.vl_fob) AS fob
        FROM movimentos m
        WHERE m.fluxo = ? AND m.ano IN ({marcadores}){filtro_sql}
        GROUP BY m.ano, m.mes
        ORDER BY m.ano, m.mes
        """,
        [fluxo, *anos, *filtro_params],
    )
    return _linhas(cursor)


def ranking_ufs(
    con: duckdb.DuckDBPyConnection,
    fluxo: str,
    ano_base: int,
    ano_comp: int,
    mes_ini: int = 1,
    mes_fim: int = 12,
    ncm: str | None = None,
) -> list[dict]:
    """Valor FOB por UF nos dois anos, do maior para o menor no ano de comparação.

    ``participacao_pct`` é a parte da UF no total do ano de comparação. Não recebe filtro de UF
    de propósito: a tela precisa mostrar todas para o usuário poder trocar de UF.
    """
    fluxo = _checar_fluxo(fluxo)
    filtro_sql, filtro_params = "", []
    if ncm:
        if not ncm.isdigit():
            raise ValueError("ncm deve conter só dígitos (ex.: 85176255 ou o prefixo 8517)")
        filtro_sql = " AND m.ncm LIKE ?"
        filtro_params.append(f"{ncm}%")
    cursor = con.execute(
        f"""
        WITH agregado AS (
            SELECT m.uf,
                   sum(CASE WHEN m.ano = ? THEN m.vl_fob ELSE 0 END) AS fob_base,
                   sum(CASE WHEN m.ano = ? THEN m.vl_fob ELSE 0 END) AS fob_comp
            FROM movimentos m
            WHERE m.fluxo = ? AND m.ano IN (?, ?) AND m.mes BETWEEN ? AND ?{filtro_sql}
            GROUP BY m.uf
        )
        SELECT a.uf,
               coalesce(u.no_uf, a.uf) AS nome,
               a.fob_base,
               a.fob_comp,
               a.fob_comp - a.fob_base AS variacao_abs,
               CASE WHEN a.fob_base > 0
                    THEN round(100.0 * (a.fob_comp - a.fob_base) / a.fob_base, 1) END AS variacao_pct,
               round(100.0 * a.fob_comp / nullif(sum(a.fob_comp) OVER (), 0), 1) AS participacao_pct
        FROM agregado a
        LEFT JOIN uf u ON u.sg_uf = a.uf
        WHERE a.fob_base > 0 OR a.fob_comp > 0
        ORDER BY a.fob_comp DESC
        """,
        [ano_base, ano_comp, fluxo, ano_base, ano_comp, mes_ini, mes_fim, *filtro_params],
    )
    return _linhas(cursor)


# A nomenclatura oficial (NCM) usa termos técnicos: ninguém escreve "carro" ali, é "automóveis".
# Estes apelidos são traduzidos para o radical que aparece na descrição oficial.
SINONIMOS_BUSCA = {
    "carro": "automove",
    "carros": "automove",
    "moto": "motociclet",
    "motos": "motociclet",
    "remedio": "medicament",
    "remedios": "medicament",
}


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")


def buscar_ncm(con: duckdb.DuckDBPyConnection, texto: str, limite: int = 30) -> list[dict]:
    """Procura produtos (NCM) por nome ou por código.

    - Só dígitos: NCMs que começam com esse código (``8517`` acha todos os 8517xxxx).
    - Texto: todas as palavras precisam aparecer na descrição oficial, sem diferenciar
      maiúsculas nem acentos; apelidos comuns (carro, celular) viram o termo oficial.

    Devolve até ``limite`` linhas ``{ncm, descricao}``, dos produtos que mais movimentaram valor
    (FOB, todos os anos carregados) para os menos; empate por código. Quem chama pode pedir
    ``limite + 1`` para saber se há mais resultados do que cabe na tela.
    """
    texto = texto.strip()
    if not texto:
        return []
    if texto.isdigit():
        condicao, params = "co_ncm LIKE ? ESCAPE '\\'", [f"{texto}%"]
    else:
        palavras = [SINONIMOS_BUSCA.get(p, p) for p in _sem_acento(texto).split()]
        condicao = " AND ".join(
            ["strip_accents(lower(coalesce(no_ncm_por, ''))) LIKE ? ESCAPE '\\'"] * len(palavras)
        )
        params = ["%" + p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
                  for p in palavras]
    cursor = con.execute(
        f"""
        SELECT n.co_ncm AS ncm, coalesce(n.no_ncm_por, '') AS descricao
        FROM ncm n
        LEFT JOIN (SELECT ncm, sum(vl_fob) AS total FROM movimentos GROUP BY ncm) v
               ON v.ncm = n.co_ncm
        WHERE {condicao.replace("co_ncm", "n.co_ncm").replace("no_ncm_por", "n.no_ncm_por")}
        ORDER BY coalesce(v.total, 0) DESC, n.co_ncm
        LIMIT ?
        """,
        [*params, limite],
    )
    return _linhas(cursor)
