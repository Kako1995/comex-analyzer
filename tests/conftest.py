"""Dados fictícios no mesmo formato dos arquivos reais do MDIC (ver comex/carga.py)."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from comex import carga

CAB_EXP = ["CO_ANO", "CO_MES", "CO_NCM", "CO_UNID", "CO_PAIS", "SG_UF_NCM", "CO_VIA", "CO_URF",
           "QT_ESTAT", "KG_LIQUIDO", "VL_FOB"]
CAB_IMP = CAB_EXP + ["VL_FRETE", "VL_SEGURO"]
NUMERICAS = {"QT_ESTAT", "KG_LIQUIDO", "VL_FOB", "VL_FRETE", "VL_SEGURO"}


def escrever_csv(caminho: Path, cabecalho: list[str], linhas: list[list], encoding: str) -> None:
    """Escreve como o MDIC: ``;``, texto entre aspas, números sem aspas, CRLF."""

    def campo(coluna: str, valor: object) -> str:
        return str(valor) if coluna in NUMERICAS else f'"{valor}"'

    texto = ";".join(f'"{c}"' for c in cabecalho) + "\r\n"
    for linha in linhas:
        texto += ";".join(campo(c, v) for c, v in zip(cabecalho, linha)) + "\r\n"
    caminho.write_bytes(texto.encode(encoding))


@pytest.fixture
def pasta_dados(tmp_path: Path) -> Path:
    brutos, tabelas = tmp_path / "brutos", tmp_path / "tabelas"
    brutos.mkdir()
    tabelas.mkdir()

    # --- exportação -------------------------------------------------------------------------
    # 2024 completo (meses 1 a 12); 2025 só até o mês 6.
    exp_2024 = [
        [2024, "01", "85176255", "11", "249", "SP", "04", "0817600", 10, 100, 1_000_000],
        [2024, "12", "85176255", "11", "249", "SP", "04", "0817600", 10, 100, 500_000],
        [2024, "03", "12019000", "10", "160", "PR", "01", "0917800", 900, 900_000, 2_000_000],
        [2024, "09", "12019000", "10", "160", "PR", "01", "0917800", 450, 450_000, 1_000_000],
    ]
    exp_2025 = [
        [2025, "01", "85176255", "11", "249", "SP", "04", "0817600", 30, 300, 3_000_000],
        [2025, "03", "12019000", "10", "160", "PR", "01", "0917800", 450, 450_000, 1_000_000],
        [2025, "06", "99999999", "10", "160", "PR", "01", "0917800", 5, 5, 700_000],  # NCM nova
    ]
    escrever_csv(brutos / "EXP_2024.csv", CAB_EXP, exp_2024, "ascii")
    escrever_csv(brutos / "EXP_2025.csv", CAB_EXP, exp_2025, "ascii")

    # --- importação (tem frete e seguro) ----------------------------------------------------
    imp_2025 = [
        [2025, "02", "85176255", "11", "160", "SP", "04", "0817600", 50, 500, 900_000, 90_000, 9_000],
        [2025, "02", "85176255", "11", "249", "SP", "01", "0917800", 50, 500, 100_000, 10_000, 1_000],
    ]
    escrever_csv(brutos / "IMP_2025.csv", CAB_IMP, imp_2025, "ascii")

    # --- tabelas auxiliares (ISO-8859-1, com acentos) ---------------------------------------
    cab_ncm = ["CO_NCM", "CO_UNID", "CO_SH6", "CO_PPE", "CO_PPI", "CO_FAT_AGREG", "CO_CUCI_ITEM",
               "CO_CGCE_N3", "CO_SIIT", "CO_ISIC_CLASSE", "CO_EXP_SUBSET", "NO_NCM_POR",
               "NO_NCM_ESP", "NO_NCM_ING"]
    ncms = [
        ["85176255", "11", "851762", "1", "1", "03", "1", "1", "1", "1", "1",
         "Aparelhos de telecomunicação por corrente portadora", "x", "x"],
        ["12019000", "10", "120190", "1", "1", "03", "1", "1", "1", "1", "1",
         "Soja, mesmo triturada, exceto para semeadura", "x", "x"],
    ]
    escrever_csv(tabelas / "NCM.csv", cab_ncm, ncms, "latin-1")
    escrever_csv(
        tabelas / "PAIS.csv",
        ["CO_PAIS", "CO_PAIS_ISON3", "CO_PAIS_ISOA3", "NO_PAIS", "NO_PAIS_ING", "NO_PAIS_ESP"],
        [["249", "840", "USA", "Estados Unidos", "United States", "Estados Unidos"],
         ["160", "156", "CHN", "China", "China", "China"],
         ["156", "124", "CAN", "Canadá", "Canada", "Canadá"]],
        "latin-1",
    )
    escrever_csv(tabelas / "UF.csv", ["CO_UF", "SG_UF", "NO_UF", "NO_REGIAO"],
                 [["35", "SP", "São Paulo", "REGIAO SUDESTE"], ["41", "PR", "Paraná", "REGIAO SUL"]],
                 "latin-1")
    escrever_csv(tabelas / "VIA.csv", ["CO_VIA", "NO_VIA"],
                 [["01", "MARITIMA"], ["04", "AEREA"]], "latin-1")
    escrever_csv(tabelas / "URF.csv", ["CO_URF", "NO_URF"],
                 [["0817600", "0817600 - AEROPORTO DE VIRACOPOS"],
                  ["0917800", "0917800 - PORTO DE PARANAGUÁ"]], "latin-1")
    return tmp_path


@pytest.fixture
def con(pasta_dados: Path) -> duckdb.DuckDBPyConnection:
    conexao = duckdb.connect(":memory:")
    carga.carregar_tudo(conexao, pasta_dados)
    return conexao
