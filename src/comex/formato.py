"""Formatação de números e rótulos no padrão brasileiro (milhar com ponto, decimal com vírgula)."""

from __future__ import annotations

MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def _br(numero: float, casas: int) -> str:
    texto = f"{numero:,.{casas}f}"
    return texto.replace(",", "#").replace(".", ",").replace("#", ".")


def usd_compacto(valor: float | None) -> str:
    """US$ em unidade legível: 4321518114 -> 'US$ 4,32 bi'; 700000 -> 'US$ 700 mil'."""
    if valor is None:
        return "—"
    sinal = "-" if valor < 0 else ""
    v = abs(valor)
    if v >= 1e9:
        corpo = f"{_br(v / 1e9, 2)} bi"
    elif v >= 1e6:
        corpo = f"{_br(v / 1e6, 1)} mi"
    elif v >= 1e3:
        corpo = f"{_br(v / 1e3, 0)} mil"
    else:
        corpo = _br(v, 0)
    return f"{sinal}US$ {corpo}"


def variacao_pct(valor: float | None) -> str:
    """Variação percentual com sinal: 107.5 -> '+107,5%'. Sem base de comparação -> '—'."""
    if valor is None:
        return "—"
    return f"{valor:+,.1f}".replace(",", "#").replace(".", ",").replace("#", ".") + "%"


def percentual(valor: float | None) -> str:
    """Participação: 71.8 -> '71,8%'."""
    return "—" if valor is None else f"{_br(valor, 1)}%"


def rotulo_ncm(ncm: str, descricao: str, limite: int = 46) -> str:
    """Rótulo curto para eixo de gráfico: '12019000 · Soja, mesmo triturada, exceto…'."""
    texto = descricao if len(descricao) <= limite else descricao[: limite - 1].rstrip() + "…"
    return f"{ncm} · {texto}"


def inteiro(valor: float | None) -> str:
    """Número inteiro com milhar em ponto: 4321518114 -> '4.321.518.114'."""
    return "—" if valor is None else _br(valor, 0)
