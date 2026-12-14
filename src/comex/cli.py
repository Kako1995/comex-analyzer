"""Linha de comando: ``comex carregar | info | crescimento | modal | paises``."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import duckdb

from . import carga, consultas

RAIZ = Path(__file__).resolve().parents[2]


def _tabela(linhas: list[dict], largura_max: int = 60) -> str:
    """Tabela de texto: números à direita, milhar com ponto e decimal com vírgula."""
    if not linhas:
        return "(nenhum resultado)"
    colunas = list(linhas[0])
    numericas = {
        c for c in colunas if any(isinstance(linha[c], (int, float)) for linha in linhas)
    }

    def fmt(valor: object) -> str:
        if valor is None:
            return "-"
        if isinstance(valor, float):
            return f"{valor:,.1f}".replace(",", "#").replace(".", ",").replace("#", ".")
        if isinstance(valor, int):
            return f"{valor:,}".replace(",", ".")
        texto = str(valor)
        return texto if len(texto) <= largura_max else texto[: largura_max - 1] + "…"

    celulas = [[fmt(linha[c]) for c in colunas] for linha in linhas]
    larguras = [max(len(c), *(len(r[i]) for r in celulas)) for i, c in enumerate(colunas)]

    def alinhar(texto: str, i: int) -> str:
        return texto.rjust(larguras[i]) if colunas[i] in numericas else texto.ljust(larguras[i])

    sai = ["  ".join(alinhar(c, i) for i, c in enumerate(colunas))]
    sai.append("  ".join("-" * w for w in larguras))
    sai += ["  ".join(alinhar(v, i) for i, v in enumerate(r)) for r in celulas]
    return "\n".join(sai)


def _conectar(args: argparse.Namespace) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(args.db))


def _periodo(args: argparse.Namespace, con, fluxo: str, base: int, comp: int) -> tuple[int, int]:
    if args.meses:
        ini, fim = (int(x) for x in args.meses.split("-"))
        return ini, fim
    return consultas.periodo_comparavel(con, fluxo, base, comp)


def cmd_carregar(args: argparse.Namespace) -> int:
    con = _conectar(args)
    resumo = carga.carregar_tudo(con, args.dados)
    if not resumo:
        print(f"Nenhum arquivo encontrado em {args.dados}. Veja o README (seção Dados).")
        return 1
    for arquivo, linhas in resumo.items():
        print(f"{arquivo}: {linhas:,} linhas".replace(",", "."))
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    con = _conectar(args)
    for fluxo in consultas.FLUXOS:
        for ano, mes in consultas.meses_disponiveis(con, fluxo).items():
            aviso = "" if mes == 12 else f"  <- ano INCOMPLETO (até o mês {mes})"
            print(f"{fluxo} {ano}: meses 1 a {mes}{aviso}")
    return 0


def cmd_crescimento(args: argparse.Namespace) -> int:
    con = _conectar(args)
    ini, fim = _periodo(args, con, args.fluxo, args.base, args.comparar)
    print(f"{args.fluxo.upper()} {args.base} -> {args.comparar}, meses {ini} a {fim} (US$ FOB)\n")
    linhas = consultas.crescimento_ncm(
        con, args.fluxo, args.base, args.comparar, ini, fim,
        uf=args.uf, urf=args.urf, via=args.via, min_fob_base=args.min_fob, limite=args.limite,
    )
    print(_tabela(linhas))
    return 0


def cmd_modal(args: argparse.Namespace) -> int:
    con = _conectar(args)
    ini, fim = (int(x) for x in args.meses.split("-")) if args.meses else (1, 12)
    print(f"{args.fluxo.upper()} {args.ano}, meses {ini} a {fim}\n")
    print(_tabela(consultas.divisao_modal(con, args.fluxo, args.ano, ini, fim, args.uf, args.ncm)))
    return 0


def cmd_paises(args: argparse.Namespace) -> int:
    con = _conectar(args)
    ini, fim = (int(x) for x in args.meses.split("-")) if args.meses else (1, 12)
    print(f"{args.fluxo.upper()} {args.ano}, NCM {args.ncm}*, meses {ini} a {fim}\n")
    linhas = consultas.principais_paises(
        con, args.fluxo, args.ncm, args.ano, ini, fim, args.uf, args.limite
    )
    print(_tabela(linhas))
    return 0


def cmd_painel(args: argparse.Namespace) -> int:
    """Abre o painel Streamlit no navegador."""
    try:
        import streamlit  # noqa: F401
    except ImportError:
        print('Streamlit não está instalado. Rode: pip install -e ".[painel]"', file=sys.stderr)
        return 2
    script = Path(__file__).with_name("painel.py")
    ambiente = {**os.environ, "COMEX_DB": str(args.db)}
    comando = [sys.executable, "-m", "streamlit", "run", str(script), "--server.port", str(args.porta)]
    return subprocess.call(comando, cwd=RAIZ, env=ambiente)


def montar_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="comex", description="Analisador do Comex Stat (MDIC)")
    p.add_argument("--db", type=Path, default=RAIZ / "dados" / "comex.duckdb")
    p.add_argument("--dados", type=Path, default=RAIZ / "dados")
    sub = p.add_subparsers(dest="comando", required=True)

    sub.add_parser("carregar", help="carrega os CSVs de dados/ no banco").set_defaults(f=cmd_carregar)
    sub.add_parser("info", help="mostra anos e meses disponíveis").set_defaults(f=cmd_info)
    pn = sub.add_parser("painel", help="abre o painel no navegador (precisa do extra [painel])")
    pn.add_argument("--porta", type=int, default=8501)
    pn.set_defaults(f=cmd_painel)

    c = sub.add_parser("crescimento", help="NCMs que mais cresceram entre dois anos")
    c.add_argument("fluxo", choices=["EXP", "IMP", "exp", "imp"])
    c.add_argument("base", type=int, help="ano-base")
    c.add_argument("comparar", type=int, help="ano de comparação")
    c.add_argument("--meses", help="período, ex. 1-6 (padrão: meses presentes nos dois anos)")
    c.add_argument("--uf")
    c.add_argument("--urf", help="código da URF (porto/aeroporto/fronteira), ex. 0917800")
    c.add_argument("--via", help="código da via, ex. 01 (marítima)")
    c.add_argument("--min-fob", type=int, default=100_000, help="FOB mínimo no ano-base (US$)")
    c.add_argument("--limite", type=int, default=20)
    c.set_defaults(f=cmd_crescimento)

    m = sub.add_parser("modal", help="divisão por via de transporte")
    m.add_argument("fluxo", choices=["EXP", "IMP", "exp", "imp"])
    m.add_argument("ano", type=int)
    m.add_argument("--meses")
    m.add_argument("--uf")
    m.add_argument("--ncm", help="NCM ou prefixo")
    m.set_defaults(f=cmd_modal)

    pa = sub.add_parser("paises", help="principais países de destino/origem de um NCM")
    pa.add_argument("fluxo", choices=["EXP", "IMP", "exp", "imp"])
    pa.add_argument("ncm", help="NCM ou prefixo, só dígitos")
    pa.add_argument("ano", type=int)
    pa.add_argument("--meses")
    pa.add_argument("--uf")
    pa.add_argument("--limite", type=int, default=10)
    pa.set_defaults(f=cmd_paises)
    return p


def main(argv: list[str] | None = None) -> int:
    args = montar_parser().parse_args(argv)
    try:
        return args.f(args)
    except (ValueError, duckdb.Error) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
