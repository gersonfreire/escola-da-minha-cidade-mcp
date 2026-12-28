"""Testes contra os arquivos reais do INEP (fora da rodada normal).

Baixam de verdade — taxas de rendimento (~33 MB) e um arquivo do IDEB
por município (~25 MB) — e conferem schema, cobertura e componentes
medidos em docs/validacao-taxas-rendimento.md e
docs/validacao-real-inep.md. Rode com: pytest -m fonte_real
"""

from __future__ import annotations

import pytest

from escola_da_minha_cidade_mcp.ingestao import (
    URL_IDEB,
    URL_RENDIMENTO,
    baixar_com_retomada,
    ler_ideb,
    ler_rendimento,
)

pytestmark = pytest.mark.fonte_real


def test_taxas_de_rendimento_reais_2025(tmp_path):
    caminho = baixar_com_retomada(
        URL_RENDIMENTO.format(ano=2025),
        tmp_path / "tx_rend_municipios_2025.zip",
    )
    registros, relatorio = ler_rendimento(caminho, ano=2025)
    assert relatorio["formato"] == "tecnico_inep"
    assert relatorio["anos"] == [2025]
    assert relatorio["municipios"] >= 5500
    assert relatorio["taxa_nao_resposta_na_fonte"] is False
    # Faltante nunca vira zero: as três taxas faltam juntas no recorte
    # sem matrícula, e onde existem somam 100% (arredondamento da fonte).
    for registro in registros:
        taxas = [
            registro["taxa_aprovacao"],
            registro["taxa_reprovacao"],
            registro["taxa_abandono"],
        ]
        assert all(taxa is None for taxa in taxas) or all(
            taxa is not None for taxa in taxas
        )
        if taxas[0] is not None:
            assert abs(sum(taxas) - 100.0) <= 0.3


def test_ideb_real_municipios_componentes_2025(tmp_path):
    caminho = baixar_com_retomada(
        URL_IDEB.format(etapa="anos_iniciais", nivel="municipios", ano=2025),
        tmp_path / "divulgacao_anos_iniciais_municipios_2025.zip",
    )
    registros, relatorio = ler_ideb(caminho, "anos_iniciais", "municipios")
    # Componentes no arquivo real: VL_INDICADOR_REND_<ano> e
    # VL_NOTA_MEDIA_<ano>, ao lado de VL_OBSERVADO_<ano>.
    assert relatorio["componentes_encontrados"] == {
        "indicador_rendimento": True,
        "nota_saeb_media": True,
    }
    assert relatorio["anos_na_serie"][-1] == 2025
    com_ideb = [
        registro for registro in registros
        if registro["ano"] == 2025 and registro["ideb"] is not None
    ]
    assert len(com_ideb) > 10000
    assert all(
        registro["indicador_rendimento"] is not None
        and registro["nota_saeb_media"] is not None
        for registro in com_ideb
    )
