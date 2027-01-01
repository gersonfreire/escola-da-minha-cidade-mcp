"""Roteiros prontos (prompts MCP), no padrão dos projetos irmãos.

Cada roteiro orienta a consulta pelas ferramentas do MVP e fixa as
ressalvas da fonte: ano do dado declarado, IDEB com contexto e sem
ranking de escolas, escola sem IDEB divulgado dita assim (nunca zero) e
nenhum número inventado quando não há base local nem download da
base leve.
"""

from __future__ import annotations

_GUARDA = (
    "Declare qual base respondeu (fonte.base: completa ou leve por "
    "município, sem lista nominal de escolas da cidade). Se a "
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


def comparar_escolas_da_familia(
    escola_a: str, escola_b: str, cidade: str = "", uf: str = ""
) -> str:
    onde = f" em {cidade}, {uf}" if cidade and uf else ""
    return (
        f"Compare as escolas {escola_a} e {escola_b}{onde} com "
        "comparar_escolas_da_familia, informando a cidade/UF em cada "
        "entrada quando o nome se repetir. Se a resposta disser que "
        "um nome é ambíguo, apresente as candidatas com cidade/UF e "
        "rede e pergunte qual é a escola — não escolha sozinho. "
        "Apresente o quadro lado a lado na ordem informada, sem "
        "ranking e sem recomendar matrícula: rede, etapas, "
        "matrículas, IDEB por etapa com ano e cobertura, rendimento "
        "do município/rede rotulado como agregado, infraestrutura "
        "declarada e alunos por turma/docente com o método. "
        "Diferença recusada (comparavel=false) é dita com o motivo, "
        "nunca calculada por fora. Termine com as perguntas para a "
        "visita de cada escola, separando fato da fonte, lacuna da "
        "fonte e pergunta sugerida, e ofereça o cartão textual "
        "compartilhável como veio, com anos, limites e links. Se a "
        "pessoa pedir relatório ou planilha, chame com "
        "formato='markdown' ou 'csv' e apresente o campo conteudo "
        "como veio. "
        + _GUARDA
        + _RESSALVAS
    )


def escolas_que_avancaram_na_cidade(cidade: str, uf: str = "") -> str:
    onde = f"{cidade}, {uf}" if uf else cidade
    return (
        f"Use escolas_que_avancaram_cidade para {onde}. Conte as "
        "histórias de melhoria com contexto: por etapa, os dois "
        "ciclos do IDEB comparados com ano, quantas escolas são "
        "comparáveis de quantas do universo (denominador e "
        "cobertura, com o alerta se ficar abaixo do limiar "
        "declarado) e quantas ficaram fora por ausência de IDEB "
        "num dos ciclos, com o motivo. Apresente as escolas que "
        "avançaram e as com queda na ordem da variação, sem "
        "ranking de qualidade e sem recomendar matrícula, com "
        "rendimento do município/rede rotulado como agregado, "
        "infraestrutura declarada e o movimento da rede no mesmo "
        "período ao lado. Queda é dita sem linguagem de culpa. "
        "Termine com o roteiro de perguntas para o conselho "
        "escolar (fato da fonte, lacuna da fonte e pergunta "
        "sugerida) e ofereça o cartão compartilhável como veio, "
        "com cobertura, limites e links. Se a pessoa pedir "
        "relatório ou planilha, chame com formato='markdown' ou "
        "'csv' e apresente o campo conteudo como veio. "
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


def escolas_sem_itens_essenciais_na_cidade(
    cidade: str, uf: str = ""
) -> str:
    onde = f"{cidade}, {uf}" if uf else cidade
    return (
        f"Use escolas_sem_itens_essenciais_cidade para {onde}. "
        "Apresente, item a item da lista declarada, quantas escolas "
        "declararam não ter o item de quantas declararam "
        "(denominador e cobertura de declaração, com o alerta se "
        "ficar abaixo do limiar declarado) e quantas ficaram sem "
        "declaração — sem declaração nunca é 'não tem' e as duas "
        "listas vão separadas, em ordem alfabética neutra, sem "
        "ranking de qualidade e sem recomendar matrícula. Diga o "
        "ano do Censo, a rede e a etapa do recorte e os limites: "
        "item declarado não diz estado nem uso, internet declarada "
        "não diz se é para alunos, sem endereço na fonte e ENEM "
        "por escola não divulgado desde 2015. Termine com o "
        "roteiro de cobrança para a secretaria e o conselho "
        "(fato da fonte, lacuna da fonte, documento a pedir e "
        "pergunta sugerida) e ofereça o cartão compartilhável "
        "como veio, com denominador, limites e links. Se a pessoa "
        "pedir relatório ou planilha, chame com "
        "formato='markdown' ou 'csv' e apresente o campo conteudo "
        "como veio. "
        + _GUARDA
        + _RESSALVAS
    )


def tamanho_das_turmas_na_cidade(cidade: str, uf: str = "") -> str:
    onde = f"{cidade}, {uf}" if uf else cidade
    return (
        f"Use tamanho_das_turmas_cidade para {onde}. Apresente a "
        "distribuição entre escolas da média de alunos por turma "
        "de cada escola: mediana, percentis 25/75, razão pareada "
        "e faixas declaradas, por rede e por etapa, sempre com "
        "denominador (universo, escolas no cálculo, fora do "
        "cálculo por motivo e cobertura, com o alerta se ficar "
        "abaixo do limiar declarado) e o ano do Censo. Diga que "
        "a unidade é a escola — média da escola inteira, não o "
        "tamanho de cada turma nem a turma de um aluno —, que "
        "turmas não são por etapa nem por turno (por etapa vai "
        "a média total das escolas que a oferecem, sem tamanho "
        "de turma da etapa inventado), que matrícula por turma "
        "não é vaga livre, sem endereço na fonte e ENEM por "
        "escola não divulgado desde 2015, sem ranking de "
        "qualidade e sem recomendar matrícula. Evolução entre "
        "anos só quando a resposta a trouxer; ausência declarada "
        "é dita com o motivo, nunca estimada. Termine com o "
        "roteiro de perguntas para famílias e conselho escolar "
        "(fato da fonte, lacuna da fonte, documento a pedir e "
        "pergunta sugerida) e ofereça o cartão compartilhável "
        "como veio, com denominador, limites e fonte. Se a "
        "pessoa pedir relatório ou planilha, chame com "
        "formato='markdown' ou 'csv' e apresente o campo conteudo "
        "como veio. "
        + _GUARDA
        + _RESSALVAS
    )


def inclusao_educacao_especial_na_cidade(cidade: str, uf: str = "") -> str:
    onde = f"{cidade}, {uf}" if uf else cidade
    return (
        f"Use inclusao_educacao_especial_cidade para {onde}. "
        "Apresente só os agregados declarados no Censo: "
        "matrículas de educação especial no total, em classe "
        "comum e em classe exclusiva, por rede e por etapa, "
        "sempre com denominador (universo de escolas em "
        "atividade, escolas que declararam, cobertura de "
        "declaração com o alerta se ficar abaixo do limiar "
        "declarado e percentual sobre as matrículas totais "
        "pareadas) e o ano do Censo. Apresente a oferta de "
        "atendimento educacional especializado (AEE) declarada, "
        "inclusive entre as escolas com alguma matrícula de "
        "educação especial, os docentes da educação especial e "
        "o contexto de acessibilidade (sala de recursos, "
        "material pedagógico, banheiro acessível e recursos de "
        "acessibilidade) com percentual e denominador. Não "
        "identifique aluno nem escola, não monte lista de "
        "escolas 'inclusivas', sem diagnóstico, sem ranking de "
        "qualidade e sem recomendar matrícula; AEE declarado "
        "não garante vaga nem atendimento, ausência nunca vira "
        "zero, sem endereço na fonte e ENEM por escola não "
        "divulgado desde 2015. Evolução entre anos só quando a "
        "resposta a trouxer; parcialidade de asset leve anterior "
        "é dita com o motivo, nunca estimada. Termine com o "
        "roteiro de perguntas para famílias e conselho escolar "
        "(fato da fonte, lacuna da fonte, documento a pedir e "
        "pergunta sugerida) e ofereça o cartão compartilhável "
        "como veio, com denominador, limites e fonte. Se a "
        "pessoa pedir relatório ou planilha, chame com "
        "formato='markdown' ou 'csv' e apresente o campo conteudo "
        "como veio. "
        + _GUARDA
        + _RESSALVAS
    )
