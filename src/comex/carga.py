"""Carga dos CSVs do MDIC em um banco DuckDB.

Formato dos arquivos (confirmado nos arquivos reais de 2022):
- separador ``;``, campos de texto entre aspas, quebra de linha CRLF;
- movimentação (``EXP_AAAA.csv`` / ``IMP_AAAA.csv``) é ASCII;
- tabelas auxiliares (``NCM.csv``, ``PAIS.csv``...) são ISO-8859-1.

Os códigos (NCM, país, via, URF) são guardados como texto para não perder zeros à esquerda.
"""

from __future__ import annotations

import re
from pathlib import Path

import duckdb

PADRAO_MOVIMENTO = re.compile(r"^(EXP|IMP)_(\d{4})\.csv$")

# tabela -> (arquivo, colunas que importam)
TABELAS_AUXILIARES = {
    "ncm": ("NCM.csv", ["CO_NCM", "CO_SH6", "NO_NCM_POR"]),
    "pais": ("PAIS.csv", ["CO_PAIS", "NO_PAIS"]),
    "uf": ("UF.csv", ["SG_UF", "NO_UF", "NO_REGIAO"]),
    "via": ("VIA.csv", ["CO_VIA", "NO_VIA"]),
    "urf": ("URF.csv", ["CO_URF", "NO_URF"]),
}

_TIPOS_MOVIMENTO = {
    "CO_ANO": "INTEGER",
    "CO_MES": "INTEGER",
    "CO_NCM": "VARCHAR",
    "CO_UNID": "VARCHAR",
    "CO_PAIS": "VARCHAR",
    "SG_UF_NCM": "VARCHAR",
    "CO_VIA": "VARCHAR",
    "CO_URF": "VARCHAR",
    "QT_ESTAT": "BIGINT",
    "KG_LIQUIDO": "BIGINT",
    "VL_FOB": "BIGINT",
}
_TIPOS_IMPORTACAO = {**_TIPOS_MOVIMENTO, "VL_FRETE": "BIGINT", "VL_SEGURO": "BIGINT"}


def criar_esquema(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS movimentos (
            fluxo      VARCHAR NOT NULL,   -- 'EXP' ou 'IMP'
            ano        INTEGER NOT NULL,
            mes        INTEGER NOT NULL,
            ncm        VARCHAR NOT NULL,
            pais       VARCHAR,
            uf         VARCHAR,
            via        VARCHAR,
            urf        VARCHAR,
            kg_liquido BIGINT,
            vl_fob     BIGINT,             -- US$ FOB
            vl_frete   BIGINT,             -- só existe em importação
            vl_seguro  BIGINT              -- só existe em importação
        )
        """
    )


def _literal(valor: str) -> str:
    """Escapa um valor para uso como literal SQL (usado só em caminhos de arquivo)."""
    return "'" + valor.replace("'", "''") + "'"


def carregar_movimento(con: duckdb.DuckDBPyConnection, arquivo: Path) -> int:
    """Carrega um ``EXP_AAAA.csv`` ou ``IMP_AAAA.csv``. Recarregar o mesmo ano substitui os dados."""
    casou = PADRAO_MOVIMENTO.match(arquivo.name)
    if not casou:
        raise ValueError(f"Nome de arquivo inesperado: {arquivo.name} (esperado EXP_AAAA.csv)")
    fluxo, ano = casou.group(1), int(casou.group(2))
    tipos = _TIPOS_IMPORTACAO if fluxo == "IMP" else _TIPOS_MOVIMENTO
    colunas = ", ".join(f"'{nome}': '{tipo}'" for nome, tipo in tipos.items())
    frete = "VL_FRETE" if fluxo == "IMP" else "NULL"
    seguro = "VL_SEGURO" if fluxo == "IMP" else "NULL"

    origem = f"read_csv({_literal(str(arquivo))}, delim=';', header=true, encoding='utf-8', columns={{{colunas}}})"

    # Recusa o arquivo se o ano dos dados não bater com o do nome (evita misturar anos).
    (divergentes,) = con.execute(
        f"SELECT count(*) FROM {origem} WHERE CO_ANO <> ?", [ano]
    ).fetchone()
    if divergentes:
        raise ValueError(f"{arquivo.name}: {divergentes} linhas com CO_ANO diferente de {ano}")

    criar_esquema(con)
    con.execute("DELETE FROM movimentos WHERE fluxo = ? AND ano = ?", [fluxo, ano])
    con.execute(
        f"""
        INSERT INTO movimentos
        SELECT ?, CO_ANO, CO_MES, CO_NCM, CO_PAIS, SG_UF_NCM, CO_VIA, CO_URF,
               KG_LIQUIDO, VL_FOB, {frete}, {seguro}
        FROM {origem}
        """,
        [fluxo],
    )
    (linhas,) = con.execute(
        "SELECT count(*) FROM movimentos WHERE fluxo = ? AND ano = ?", [fluxo, ano]
    ).fetchone()
    return int(linhas)


# Um ``;`` só separa campos quando está colado a um fim de campo ("..." ou NA) e a um início
# de campo ("..." ou NA). Assim um ``;`` dentro de uma descrição não quebra a linha.
_SEPARADOR = re.compile(r'(?:(?<=")|(?<=NA));(?=(?:"|NA(?:;|$)))')


def _partir_linha(linha: str) -> list[str | None]:
    """Divide uma linha das tabelas auxiliares em campos.

    Não usa o leitor de CSV padrão porque os arquivos reais do MDIC fogem do padrão:
    - há aspas soltas dentro de descrições (ex.: pneumático de 37" na NCM 40118010);
    - valores vazios aparecem como ``NA`` sem aspas (ex.: NCM 88069100, drones);
    - há campos com quebra de linha dentro das aspas (ex.: nome em inglês da NCM 15132911).
    Campos entre aspas viram texto; ``NA`` sem aspas vira ``None``.
    """
    campos: list[str | None] = []
    for bruto in _SEPARADOR.split(linha.rstrip("\r\n")):
        if bruto == "NA":
            campos.append(None)
        elif len(bruto) >= 2 and bruto.startswith('"') and bruto.endswith('"'):
            texto = bruto[1:-1].replace('""', '"')
            campos.append(texto.replace("\r\n", " ").replace("\n", " "))  # quebra dentro do campo
        else:
            raise ValueError(f"campo fora do formato esperado: {bruto[:60]!r}")
    return campos


MAX_LINHAS_POR_REGISTRO = 5


def ler_tabela_auxiliar(arquivo: Path) -> tuple[list[str | None], list[list[str | None]]]:
    """Lê uma tabela auxiliar (ISO-8859-1).

    Um registro pode ocupar mais de uma linha (quebra dentro de um campo entre aspas): junta
    linhas até o número de campos bater com o cabeçalho. Se não bater, falha com mensagem clara.
    """
    with arquivo.open(encoding="latin-1", newline="") as f:
        cabecalho = _partir_linha(f.readline())
        linhas: list[list[str | None]] = []
        numero = 1
        while True:
            bruta = f.readline()
            numero += 1
            if not bruta:
                break
            if not bruta.strip():
                continue
            inicio, registro, campos = numero, bruta, None
            for _ in range(MAX_LINHAS_POR_REGISTRO):
                try:
                    candidato = _partir_linha(registro)
                except ValueError:
                    candidato = None
                if candidato is not None and len(candidato) == len(cabecalho):
                    campos = candidato
                    break
                continuacao = f.readline()
                if not continuacao:
                    break
                numero += 1
                registro += continuacao
            if campos is None:
                raise ValueError(
                    f"{arquivo.name}, linha {inicio}: registro fora do formato esperado "
                    f"({len(cabecalho)} campos): {bruta[:80]!r}"
                )
            linhas.append(campos)
    return cabecalho, linhas


def carregar_tabela_auxiliar(con: duckdb.DuckDBPyConnection, nome: str, arquivo: Path) -> int:
    _, colunas = TABELAS_AUXILIARES[nome]
    cabecalho, linhas = ler_tabela_auxiliar(arquivo)
    faltando = [c for c in colunas if c not in cabecalho]
    if faltando:
        raise ValueError(f"{arquivo.name}: colunas ausentes {faltando}")
    posicoes = [cabecalho.index(c) for c in colunas]
    con.execute(f"DROP TABLE IF EXISTS {nome}")
    definicao = ", ".join(f"{c.lower()} VARCHAR" for c in colunas)
    con.execute(f"CREATE TABLE {nome} ({definicao})")
    marcadores = ", ".join("?" for _ in colunas)
    con.executemany(
        f"INSERT INTO {nome} VALUES ({marcadores})",
        [[linha[i] for i in posicoes] for linha in linhas],
    )
    return len(linhas)


def carregar_tudo(con: duckdb.DuckDBPyConnection, pasta_dados: Path) -> dict[str, int]:
    """Carrega tudo o que houver em ``pasta_dados/brutos`` e ``pasta_dados/tabelas``."""
    resumo: dict[str, int] = {}
    for nome, (arquivo, _) in TABELAS_AUXILIARES.items():
        caminho = pasta_dados / "tabelas" / arquivo
        if caminho.exists():
            resumo[arquivo] = carregar_tabela_auxiliar(con, nome, caminho)
    for caminho in sorted((pasta_dados / "brutos").glob("*.csv")):
        if PADRAO_MOVIMENTO.match(caminho.name):
            resumo[caminho.name] = carregar_movimento(con, caminho)
    return resumo
