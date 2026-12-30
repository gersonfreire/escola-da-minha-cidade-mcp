"""Roteiros prontos (prompts MCP), no padrão dos projetos irmãos.

Cada roteiro orienta a consulta pelas ferramentas do MVP e fixa as
ressalvas da fonte: ano do dado declarado, IDEB com contexto e sem
ranking de escolas, escola sem IDEB divulgado dita assim (nunca zero) e
nenhum número inventado quando não há base local nem download da
base leve pré-agregada.
"""

from __future__ import annotations

_GUARDA = (
    "Declare qual base respondeu (fonte.base: completa ou leve "
    "pré-agregada por município, sem lista nominal de escolas). Se a "
    "resposta disser que não há base local e o download da base leve "
    "falhou ou está desligado, chame cobertura_e_metodologia, repasse "
    "a instrução de gerar a base completa com "
    "escola-da-minha-cidade-atualizar e não invente escola, IDEB nem "
    "número nenhum. "
)
_RESSALVAS = (
    "Declare o ano do Censo e do IDEB do bloco fonte. IDEB reflete contexto "
    "socioeconômico e participação, não só a escola: nunca ordene escolas "
    "por qualidade nem monte lista de melhores; escola sem IDEB divulgado "
    "é dita assim, nunca como zero."
)


def escolas_da_minha_cidade(cidade: str, uf: str = "") -> str:
    onde = f"{cidade}, {uf}" if uf else cidade
    return (
        f"Use a ferramenta escolas_da_cidade para {onde}. Resuma quantas "
        "escolas em atividade há por rede (municipal, estadual, federal e "
        "privada) e por etapa (creche, pré-escola, fundamental e médio), "
        "com matrículas, turmas e docentes quando vierem. Declare o filtro "
        "de situação de funcionamento e qualquer parcialidade. "
        + _GUARDA
        + _RESSALVAS
    )


def como_esta_a_educacao_da_minha_cidade(cidade: str, uf: str = "") -> str:
    onde = f"{cidade}, {uf}" if uf else cidade
    return (
        f"Use raio_x_educacao_cidade para {onde}. Apresente a rede de "
        "escolas por rede e etapa, matrículas, docentes e turmas, "
        "o IDEB da rede municipal e da estadual por etapa e, com "
        "evolucao_ideb_cidade, a evolução entre os ciclos com a cobertura "
        "de escolas com IDEB divulgado ao lado (variação recusada é dita "
        "com o motivo, nunca calculada por fora), as taxas de aprovação, "
        "reprovação e abandono por etapa e rede com o denominador "
        "declarado (taxa faltante é dita com o motivo, nunca zero; se a "
        "seção vier indisponível, repasse a instrução de carregar a "
        "planilha oficial), e quantas escolas têm "
        "biblioteca, laboratório, quadra, "
        "internet e acessibilidade, sempre com percentual e denominador. "
        "Se a pessoa pedir relatório ou documento, chame com "
        "formato='markdown' e apresente o campo conteudo como veio, com "
        "fonte, anos e aviso de parcialidade. Com o cruzamento_sugerido da "
        "resposta, ofereça consultar o mesmo município nos conectores "
        "irmãos (dinheiro federal, finanças da prefeitura e custo de vida), "
        "se estiverem instalados. "
        + _GUARDA
        + _RESSALVAS
    )


def comparar_educacao_entre_cidades(
    cidade_a: str, cidade_b: str, uf: str = ""
) -> str:
    onde_a = f"{cidade_a}, {uf}" if uf else cidade_a
    onde_b = f"{cidade_b}, {uf}" if uf else cidade_b
    return (
        f"Compare {onde_a} e {onde_b} com comparar_educacao_cidades, que já "
        "usa o mesmo ano de Censo e de IDEB dos dois lados. Apresente as "
        "cidades na ordem informada, sem ranking, com o porte de cada uma "
        "(escolas e matrículas) ao lado dos indicadores: cidade maior não "
        "é cidade melhor. Diferença que a resposta recusar "
        "(comparavel=false) é dita com o motivo, nunca calculada por fora. "
        + _GUARDA
        + _RESSALVAS
    )
