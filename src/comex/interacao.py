"""Leitura de cliques em gráficos (eventos de seleção do Streamlit), sem depender do Streamlit."""

from __future__ import annotations


def valor_selecionado(evento: object, nome: str, campo: str) -> str | None:
    """Valor do ``campo`` na seleção ``nome`` de um gráfico, ou ``None`` se nada está selecionado.

    O Streamlit devolve algo como ``{"selection": {"ncm_sel": [{"ncm": "27090010"}]}}``.
    Aceita dicionário comum ou objeto estilo ``AttributeDict``; qualquer formato inesperado
    vira ``None`` (um clique estranho não pode derrubar a tela).
    """
    try:
        selecao = evento["selection"][nome]  # type: ignore[index]
        valor = selecao[0][campo]
    except (KeyError, IndexError, TypeError):
        return None
    return None if valor is None else str(valor)


def opcoes_busca(texto: str, achados: list[dict], limite: int) -> list[tuple[str, str]]:
    """Sugestões da barra de busca de produto, como pares ``(rótulo, valor)``.

    ``achados`` são as linhas ``{ncm, descricao}`` de ``consultas.buscar_ncm`` (pedidas com
    ``limite + 1``, para saber se há mais). Se o texto é só dígitos, a primeira sugestão é o
    prefixo inteiro ("todos que começam com 8517"), porque a pessoa costuma querer o grupo.
    O valor de cada sugestão é o código NCM (ou o prefixo).
    """
    texto = texto.strip()
    mais = len(achados) > limite
    achados = achados[:limite]
    opcoes: list[tuple[str, str]] = []
    if texto.isdigit() and len(texto) < 8 and len(achados) > 1:
        sufixo = f" (mostrando {limite} de mais)" if mais else f" ({len(achados)} produtos)"
        opcoes.append((f"Todos os produtos que começam com {texto}{sufixo}", texto))
    opcoes += [(f"{a['ncm']} · {a['descricao']}", a["ncm"]) for a in achados]
    if mais and not texto.isdigit():
        opcoes.append(("… há mais resultados: digite mais palavras para refinar", ""))
    return opcoes
