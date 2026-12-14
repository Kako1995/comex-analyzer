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
