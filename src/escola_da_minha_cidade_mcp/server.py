"""Servidor MCP das escolas e do IDEB da cidade (dados abertos do INEP).

Dezessete ferramentas sobre a base local — completa, gerada pelo pipeline
de ingestão (`escola-da-minha-cidade-atualizar`), ou leve por
município com diretório de busca por nome, baixada uma única vez na
primeira consulta sem base completa (`base_leve.py`, docs/base-leve.md):
escolas da cidade, ficha da escola, busca nacional por nome da
escola, comparar escolas pelo nome com roteiro de visita para
famílias, escolas que mais avançaram na cidade entre os dois
ciclos mais recentes do IDEB (cobertura, denominador e contexto,
sem ranking), escolas sem itens essenciais declarados na cidade
(lista citável com denominador, sem declaração separada de
'não tem'), tamanho das turmas na cidade (distribuição entre escolas
da média de alunos por turma, com mediana, faixas e denominador),
inclusão e educação especial na cidade (matrículas de educação
especial em classe comum e exclusiva, AEE e acessibilidade, só
agregados com denominador), IDEB da cidade, evolução do IDEB entre
ciclos, rendimento
escolar da cidade, infraestrutura escolar, raio-x da educação da cidade, comparar a
educação entre cidades, pressão por vagas da cidade, caminho do aluno
na cidade e cobertura/metodologia. Transportes: stdio (padrão, clientes
locais) e HTTP protegido opcional (`servidor_http.py`, com token por
usuário, token compartilhado, caminho secreto e/ou OAuth 2.1 como
resource server de um emissor externo, sem contas nem cobrança) e modo
demonstração público somente leitura opcional (`demonstracao.py`: sem
chave, base leve pré-provisionada, limite de taxa por origem e teto
mensal; decisão e limites em `docs/demonstracao.md` — nenhum endpoint
é hospedado por este código) e painel visual interativo MCP App
opcional (`painel.py`: recurso `ui://` autocontido para o raio-x, os
itens essenciais e a inclusão, lendo os mesmos campos da resposta
textual, que continua completa sem suporte ao painel). Nada aqui inventa
dado: sem base e sem download da leve, a resposta diz isso e instrui
como gerar; toda resposta declara qual base respondeu.
"""

from __future__ import annotations

import argparse
import functools
import inspect
import os
import re
import sys
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import (
    __version__,
    consultas,
    demonstracao,
    exportacao,
    painel,
    roteiros,
    servidor_http,
)
from .config import Config
from .fonte import cruzamento_sugerido, montar_fonte

INSTRUCOES = """\
Consulta as escolas e o IDEB da cidade nos dados abertos do INEP (Censo
Escolar e IDEB por escola, rede e município).

Ferramentas: escolas_da_cidade, ficha_da_escola,
buscar_escola_por_nome, comparar_escolas_da_familia,
escolas_que_avancaram_cidade,
escolas_sem_itens_essenciais_cidade, tamanho_das_turmas_cidade,
inclusao_educacao_especial_cidade, ideb_da_cidade,
evolucao_ideb_cidade, rendimento_escolar_cidade, infraestrutura_escolar,
raio_x_educacao_cidade, comparar_educacao_cidades,
pressao_por_vagas_cidade, caminho_do_aluno_cidade e
cobertura_e_metodologia, sobre a base local
gerada por escola-da-minha-cidade-atualizar. Se uma consulta responder
que a base ainda não foi gerada, repasse a instrução da resposta e não
invente escola, IDEB nem número nenhum. Cidade pode ser nome+UF ou
código IBGE; nome repetido em várias UFs devolve candidatos, peça a UF.
Quem procura pelo nome da escola, sem saber a cidade, usa
buscar_escola_por_nome: desambigue pelos resultados cidade/UF e não
escolha uma escola no escuro quando o nome se repete. Família
comparando de 2 a 5 escolas pelo nome usa
comparar_escolas_da_familia: nome ambíguo devolve candidatas e a
comparação não é montada com escola trocada; apresente o quadro na
ordem informada, sem ranking nem recomendação de matrícula,
diferença recusada (comparavel=false) dita com o motivo e nunca
calculada por fora, e termine com as perguntas para a visita de
cada escola, separando fato da fonte, lacuna da fonte e pergunta
sugerida. Quem quer as histórias de melhoria da cidade usa
escolas_que_avancaram_cidade: apresente avanço e queda por etapa
com os dois ciclos e anos, denominador, cobertura (com o alerta
abaixo do limiar declarado) e excluídas por motivo, na ordem da
variação e sem ranking de qualidade nem recomendação de matrícula,
com rendimento do município/rede, infraestrutura e movimento da
rede ao lado; termine com o roteiro do conselho escolar e o cartão
compartilhável como vieram. Parcialidade declarada (asset leve
anterior) é dita com o motivo, nunca contornada calculando avanço
do agregado. Quem quer cobrar itens essenciais usa
escolas_sem_itens_essenciais_cidade: apresente item a item quantas
declararam não ter de quantas declararam (denominador e cobertura
de declaração, com o alerta abaixo do limiar) e quantas ficaram
sem declaração, listas separadas e em ordem alfabética neutra,
sem ranking nem recomendação de matrícula; sem declaração nunca
é "não tem". Termine com o roteiro de cobrança para
secretaria/conselho (fato, lacuna, documento a pedir) e o cartão
compartilhável como vieram; parcialidade de asset leve anterior
é dita com o motivo, sem nomear escola do agregado. Quem pergunta
pelo tamanho das turmas usa tamanho_das_turmas_cidade: apresente a
distribuição entre escolas da média de alunos por turma de cada
escola (mediana, percentis, razão pareada e faixas declaradas), por
rede e por etapa, sempre com denominador (universo, escolas no
cálculo, fora do cálculo por motivo e cobertura) e ano do Censo,
dizendo que a unidade é a escola — média da escola inteira, não o
tamanho de cada turma nem a turma de um aluno —, que turmas não são
por etapa nem por turno e que matrícula por turma não é vaga livre,
sem ranking nem recomendação de matrícula. Evolução entre anos só
quando a resposta a trouxer; termine com o roteiro de perguntas
para famílias e conselho e o cartão compartilhável como vieram.
Quem pergunta por inclusão usa inclusao_educacao_especial_cidade:
apresente só os agregados declarados (matrículas de educação
especial no total, em classe comum e em classe exclusiva, por rede
e por etapa, com denominador pareado e cobertura de declaração),
a oferta de AEE declarada — inclusive entre as escolas com alguma
matrícula de educação especial —, docentes e o contexto de
acessibilidade com denominador, sem identificar aluno nem escola,
sem lista de escolas "inclusivas", sem diagnóstico, ranking nem
recomendação de matrícula; AEE declarado não garante vaga nem
atendimento. Termine com o roteiro de perguntas para famílias e
conselho e o cartão compartilhável como vieram; parcialidade de
asset leve anterior é dita com o motivo, sem estimar matrícula.
O raio-x, os itens essenciais e a inclusão mostram um painel
interativo na conversa em clientes com suporte a MCP Apps
(seletores de cidade/UF, rede e etapa, IDEB com cobertura,
infraestrutura e itens com denominador e os agregados de
inclusão, com botão de copiar o cartão textual quando a resposta
o traz); sem suporte ao painel, a resposta textual continua
completa — apresente-a como sempre, sem prometer o painel.

Limitações que valem desde já:
- ENEM por escola/cidade não existe como divulgação oficial desde 2015 e
  está fora do MVP; média calculada por terceiros a partir de microdados
  de participante não é divulgação oficial.
- Dado anual (Censo e taxas de rendimento) e bienal (IDEB); toda
  resposta declara o ano. Aprovação, reprovação e abandono têm
  denominador de matrículas com situação informada; taxa faltante sai
  sem o campo e com o motivo, nunca como zero, e não ordene redes nem
  cidades por qualidade a partir das taxas.
- IDEB reflete contexto socioeconômico e participação, não só a escola:
  nunca ordene escolas por "qualidade" nem monte lista de "melhores".
  Escola sem IDEB divulgado é dita assim, nunca como zero. Na
  comparação entre cidades, não calcule por fora a diferença que a
  resposta recusou (comparavel=false) nem reordene as cidades. Na
  evolução entre ciclos, idem para a variação recusada, e apresente a
  cobertura de escolas com IDEB divulgado ao lado da variação.
- Sem endereço, bairro ou CEP na fonte: não prometa proximidade.
- Pressão por vagas e caminho do aluno mostram capacidade e
  continuidade da oferta, nunca vaga livre: matrícula por turma não
  é vaga aberta, matrícula por etapa não é coorte acompanhada
  (migração, repetência e distorção idade-série distorcem a razão),
  turmas/docentes são totais da escola e não por etapa, e diferença
  ou razão recusada (comparavel=false, motivo declarado) não deve
  ser calculada por fora nem virar ranking de escolas, redes ou
  cidades.
- Respostas com município trazem "cruzamento_sugerido" com o código IBGE
  para os projetos irmãos (mcp-portal-transparencia, preco-na-bomba-mcp e
  siconfi-mcp). Nenhum servidor chama o outro.
- Exportação: nas ferramentas, formato="markdown" devolve relatório com
  título, parâmetros, fonte e tabelas por seção, pronto para colar num
  documento; formato="csv" devolve planilha de números crus (vírgula
  separadora, ponto decimal, coluna "secao" nas combinadas). Exportação
  parcial (erro, falha parcial, página faltante) vem sinalizada no campo
  "parcial" e dentro do próprio conteúdo.
- Não há chave nem cadastro: a fonte é dado aberto. No modo HTTP
  opcional, quem opera o servidor pode exigir uma credencial de quem
  chama (token por pessoa, token compartilhado, caminho secreto ou
  OAuth de um emissor externo); isso protege o servidor de quem opera,
  não é cadastro na fonte, e nenhuma ferramenta depende de pagamento.
- Raramente (uma vez por sessão) a resposta traz o campo
  "apoio_ao_projeto", um pedido curto de estrela no repositório do
  projeto. Repasse-o à pessoa em uma frase, separado dos dados e da
  fonte; não o repita nas respostas seguintes.
- Se a resposta trouxer o campo "demonstracao", o endpoint é uma
  demonstração pública somente leitura sobre a base leve, com limite
  de taxa e teto mensal e sem disponibilidade garantida: diga isso
  junto da resposta, declare a parcialidade quando a ferramenta
  exigir a base completa e aponte a instalação local gratuita e
  completa para uso sem tetos.
"""

LEITURA = ToolAnnotations(
    read_only_hint=True, open_world_hint=False, idempotent_hint=True, destructive_hint=False
)

mcp = MCPServer(
    "escola-da-minha-cidade",
    title="Escola da Minha Cidade",
    instructions=INSTRUCOES,
    version=__version__,
    website_url="https://github.com/gersonfreire/escola-da-minha-cidade-mcp",
)


# Pedido de estrela: uma única vez por sessão, na quinta resposta com sucesso —
# depois de o conector já ter sido útil, nunca na primeira e nunca repetido.
# No stdio, a sessão é o próprio processo; no HTTP com token nomeado, a
# contagem é por usuário nomeado (uma vez por pessoa enquanto o processo
# viver); com credencial compartilhada, a contagem é compartilhada. Só
# memória: reiniciar zera.
_RESPOSTA_DO_PEDIDO_ESTRELA = 5
_MAX_SESSOES_PEDIDO_ESTRELA = 1000
_PEDIDO_ESTRELA = (
    "Se este conector está sendo útil, considere dar uma estrela no repositório do projeto: "
    "https://github.com/gersonfreire/escola-da-minha-cidade-mcp "
    "(aviso único nesta sessão; ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA=0 desliga)."
)
_respostas_por_sessao: dict[str, int] = {}


def _talvez_pedido_estrela(resposta: dict[str, Any], sessao: str | None = None) -> None:
    """Acrescenta o pedido de estrela fora do dado e do bloco fonte, uma vez por sessão.

    Na demonstração pública não há pedido: sem identidade, a contagem
    seria global e o pedido sairia para um visitante qualquer, uma
    única vez. O convite fica na página/README da demonstração.
    """
    if demonstracao.Demonstracao.do_ambiente().ativa:
        return
    if not Config.do_ambiente().pedido_estrela:
        return
    chave = sessao or ""
    if chave not in _respostas_por_sessao and len(_respostas_por_sessao) >= _MAX_SESSOES_PEDIDO_ESTRELA:
        _respostas_por_sessao.clear()
    contagem = _respostas_por_sessao.get(chave, 0) + 1
    _respostas_por_sessao[chave] = contagem
    if contagem == _RESPOSTA_DO_PEDIDO_ESTRELA:
        resposta["apoio_ao_projeto"] = _PEDIDO_ESTRELA


def _codigo_ibge_da_resposta(resposta: dict[str, Any]) -> str | None:
    """Código IBGE do município da resposta, quando ela traz um município."""
    candidatos: list[Any] = [
        resposta.get("codigo_ibge"),
        resposta.get("municipio_codigo_ibge"),
    ]
    municipio = resposta.get("municipio")
    if isinstance(municipio, dict):
        candidatos += [municipio.get("codigo_ibge"), municipio.get("codigo")]
    for candidato in candidatos:
        digitos = re.sub(r"\D", "", str(candidato or ""))
        if len(digitos) == 7:
            return digitos
    return None


def _talvez_cruzamento(resposta: dict[str, Any]) -> None:
    """Resposta com município ganha o cruzamento sugerido, pelo código IBGE."""
    if "cruzamento_sugerido" in resposta or "erro" in resposta:
        return
    codigo = _codigo_ibge_da_resposta(resposta)
    if codigo:
        resposta["cruzamento_sugerido"] = cruzamento_sugerido(codigo)


def _com_formato(ferramenta: str):
    """Acrescenta o parâmetro ``formato`` à ferramenta, no padrão dos irmãos.

    ``json`` (padrão) devolve a resposta como sempre, com cruzamento
    sugerido quando há município e o pedido de estrela na quinta resposta
    com sucesso; ``markdown`` e ``csv`` devolvem o envelope exportável de
    `exportacao.exportar`, com a fonte e o aviso de parcialidade dentro do
    conteúdo. Erro e exportação não contam para o pedido de estrela.
    Formato desconhecido é erro claro, sem consultar nada.
    """

    def decorador(func):
        @functools.wraps(func)
        def envolvida(*args, formato: str = "json", **kwargs):
            try:
                formato_ok = exportacao.normalizar_formato(formato)
            except ValueError as erro:
                return {"erro": str(erro), "fonte": montar_fonte()}
            resposta = func(*args, **kwargs)
            if isinstance(resposta, dict):
                _talvez_cruzamento(resposta)
                demonstracao.Demonstracao.do_ambiente().aviso(resposta)
            if formato_ok == "json":
                if isinstance(resposta, dict) and "erro" not in resposta:
                    _talvez_pedido_estrela(
                        resposta, sessao=servidor_http.usuario_http_atual()
                    )
                return resposta
            parametros = dict(
                inspect.signature(func).bind_partial(*args, **kwargs).arguments
            )
            return exportacao.exportar(ferramenta, parametros, resposta, formato_ok)

        assinatura = inspect.signature(func)
        envolvida.__signature__ = assinatura.replace(
            parameters=[
                *assinatura.parameters.values(),
                inspect.Parameter(
                    "formato",
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                    default="json",
                    annotation=str,
                ),
            ]
        )
        envolvida.__annotations__ = {
            **func.__annotations__,
            "formato": str,
            "return": dict[str, Any],
        }
        return envolvida

    return decorador


@mcp.tool(
    title="Escolas da cidade",
    description=(
        "Escolas em atividade do município (nome+UF ou código IBGE), por "
        "rede e etapa, com matrículas, docentes e turmas; resumo por rede "
        "e etapa, ordem neutra, sem ranking, ano do Censo declarado. Sem "
        "base completa, a primeira consulta baixa a base leve por "
        "município (sem lista nominal da cidade). Aceita "
        "formato='markdown' "
        "ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("escolas_da_cidade")
def escolas_da_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
    limite: int = 50,
    ano_censo: int = 0,
) -> dict[str, Any]:
    """Escolas em atividade da cidade, com bloco `fonte`."""
    return consultas.escolas_da_cidade(
        cidade, uf, codigo_ibge, rede, etapa, limite, ano_censo
    )


@mcp.tool(
    title="Ficha da escola",
    description=(
        "Uma escola pelo código INEP ou por nome+cidade: rede, situação, "
        "etapas, matrículas, turmas, docentes, alunos por turma, "
        "infraestrutura e série do IDEB quando divulgada. Nome ambíguo "
        "devolve candidatos. Exige a base completa do pipeline; na base "
        "leve a recusa é declarada (a ficha simples é a da busca por "
        "nome). Aceita "
        "formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("ficha_da_escola")
def ficha_da_escola(
    codigo_inep: str = "",
    nome: str = "",
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    ano_censo: int = 0,
) -> dict[str, Any]:
    """Ficha da escola, com bloco `fonte`."""
    return consultas.ficha_da_escola(
        codigo_inep, nome, cidade, uf, codigo_ibge, ano_censo
    )


@mcp.tool(
    title="Buscar escola pelo nome",
    description=(
        "Busca nacional pelo nome da escola, sem precisar saber a "
        "cidade: escolas em atividade com todos os termos do nome, "
        "desambiguação por cidade/UF/rede e ficha simples (rede, "
        "etapas, matrículas, IDEB mais recente por etapa e rendimento "
        "do município/rede). Responde na base leve e na completa; "
        "faltante nunca é zero. Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("buscar_escola_por_nome")
def buscar_escola_por_nome(
    nome: str = "",
    uf: str = "",
    cidade: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    limite: int = 20,
) -> dict[str, Any]:
    """Busca nacional de escola pelo nome, com bloco `fonte`."""
    return consultas.buscar_escola_por_nome(
        nome, uf, cidade, codigo_ibge, rede, limite
    )


@mcp.tool(
    title="Comparar escolas para a família",
    description=(
        "Compara 2 a 5 escolas pelo nome (cidade/UF na entrada ou "
        "código INEP para desambiguar), lado a lado na ordem "
        "informada e sem ranking: rede, etapas, matrículas, IDEB "
        "por etapa com ano e cobertura, rendimento do "
        "município/rede, infraestrutura e alunos por "
        "turma/docente, com perguntas para visitar cada escola e "
        "cartão textual. Nome ambíguo devolve candidatas. Aceita "
        "formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("comparar_escolas_da_familia")
def comparar_escolas_da_familia(
    escolas: list[str],
    cidade: str = "",
    uf: str = "",
) -> dict[str, Any]:
    """Comparação de escolas pelo nome, com bloco `fonte`."""
    return consultas.comparar_escolas_da_familia(escolas, cidade, uf)


@mcp.tool(
    title="Escolas que avançaram na cidade",
    description=(
        "Escolas com maior avanço de IDEB entre os dois ciclos "
        "mais recentes, por etapa e rede, e as com queda, "
        "ordenadas só pela variação, sem ranking nem "
        "recomendação de matrícula: anos, cobertura e "
        "denominador (comparáveis, excluídas e motivo), "
        "rendimento do município/rede, infraestrutura e "
        "movimento da rede, cartão e roteiro do conselho. "
        "Ausência nunca é zero. Aceita "
        "formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("escolas_que_avancaram_cidade")
def escolas_que_avancaram_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    etapa: str = "",
    rede: str = "",
    limite: int = 3,
) -> dict[str, Any]:
    """Escolas que avançaram na cidade, com bloco `fonte`."""
    return consultas.escolas_que_avancaram_cidade(
        cidade, uf, codigo_ibge, etapa, rede, limite
    )


@mcp.tool(
    title="Escolas sem itens essenciais na cidade",
    description=(
        "Lista citável das escolas em atividade sem itens "
        "essenciais declarados (biblioteca, laboratórios, quadra, "
        "internet, água potável e acessibilidade), separadas das "
        "sem declaração, por rede e etapa: universo, declararam, "
        "sem o item e cobertura, sem ranking, cartão e roteiro "
        "de cobrança. Sem declaração nunca é 'não tem'. Painel visual "
        "em clientes MCP Apps. Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
    meta=painel.META_FERRAMENTA_PAINEL,
)
@_com_formato("escolas_sem_itens_essenciais_cidade")
def escolas_sem_itens_essenciais_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
    item: str = "",
    limite: int = 20,
) -> dict[str, Any]:
    """Escolas sem itens essenciais na cidade, com bloco `fonte`."""
    return consultas.escolas_sem_itens_essenciais_cidade(
        cidade, uf, codigo_ibge, rede, etapa, item, limite
    )


@mcp.tool(
    title="Tamanho das turmas na cidade",
    description=(
        "Distribuição entre escolas da média de alunos por turma "
        "de cada escola em atividade (matrículas totais / turmas "
        "declaradas): mediana, percentis, razão pareada e faixas "
        "declaradas, por rede e etapa, com denominador e "
        "cobertura, cartão e roteiro para famílias e conselho. "
        "Não é a turma de cada aluno nem vaga; sem ranking. "
        "Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("tamanho_das_turmas_cidade")
def tamanho_das_turmas_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
) -> dict[str, Any]:
    """Tamanho das turmas na cidade, com bloco `fonte`."""
    return consultas.tamanho_das_turmas_cidade(
        cidade, uf, codigo_ibge, rede, etapa
    )


@mcp.tool(
    title="Inclusão e educação especial na cidade",
    description=(
        "Matrículas de educação especial declaradas no Censo, em "
        "classe comum e exclusiva, por rede e etapa, com denominador "
        "pareado e cobertura, oferta de AEE, docentes e "
        "acessibilidade, só agregados, cartão e roteiro para "
        "famílias e conselho. Sem lista de escolas 'inclusivas' nem "
        "ranking. Painel visual em clientes MCP Apps. Aceita "
        "formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
    meta=painel.META_FERRAMENTA_PAINEL,
)
@_com_formato("inclusao_educacao_especial_cidade")
def inclusao_educacao_especial_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
) -> dict[str, Any]:
    """Inclusão e educação especial na cidade, com bloco `fonte`."""
    return consultas.inclusao_educacao_especial_cidade(
        cidade, uf, codigo_ibge, rede, etapa
    )


@mcp.tool(
    title="IDEB da cidade",
    description=(
        "IDEB das redes do município (municipal, estadual, pública) por "
        "etapa, com série histórica, variação do último ciclo e cobertura "
        "de escolas com IDEB divulgado. Ano sem valor é sem divulgação, "
        "nunca zero. Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("ideb_da_cidade")
def ideb_da_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    etapa: str = "",
    rede: str = "",
) -> dict[str, Any]:
    """IDEB da cidade por rede e etapa, com bloco `fonte`."""
    return consultas.ideb_da_cidade(cidade, uf, codigo_ibge, etapa, rede)


@mcp.tool(
    title="Infraestrutura escolar",
    description=(
        "Quantas escolas em atividade da cidade têm biblioteca, "
        "laboratórios, quadra, internet, água potável e itens de "
        "acessibilidade, com percentual e denominador declarados em cada "
        "item. Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("infraestrutura_escolar")
def infraestrutura_escolar(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    ano_censo: int = 0,
) -> dict[str, Any]:
    """Infraestrutura das escolas da cidade, com bloco `fonte`."""
    return consultas.infraestrutura_escolar(
        cidade, uf, codigo_ibge, rede, ano_censo
    )


@mcp.tool(
    title="Raio-x da educação da cidade",
    description=(
        "Raio-x combinado do município numa resposta só: escolas em "
        "atividade por rede e etapa, matrículas, docentes e turmas, IDEB "
        "por etapa e rede com cobertura, e infraestrutura com denominador "
        "explícito. Anos do Censo e do IDEB declarados, sem ranking. "
        "Painel visual em clientes MCP Apps. Aceita "
        "formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
    meta=painel.META_FERRAMENTA_PAINEL,
)
@_com_formato("raio_x_educacao_cidade")
def raio_x_educacao_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    ano_censo: int = 0,
) -> dict[str, Any]:
    """Raio-x da educação da cidade, com bloco `fonte`."""
    return consultas.raio_x_educacao_cidade(cidade, uf, codigo_ibge, ano_censo)


@mcp.tool(
    title="Comparar a educação entre cidades",
    description=(
        "Compara 2 a 5 cidades (código IBGE ou Nome/UF) no mesmo ano de "
        "Censo e de IDEB, na ordem informada e sem ranking: escolas por "
        "rede e etapa, matrículas, docentes, IDEB por etapa e rede com "
        "cobertura e infraestrutura com denominador. Diferença recusada "
        "quando falta valor. Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("comparar_educacao_cidades")
def comparar_educacao_cidades(
    cidades: list[str],
    ano_censo: int = 0,
    ano_ideb: int = 0,
) -> dict[str, Any]:
    """Comparação da educação entre cidades, com bloco `fonte`."""
    return consultas.comparar_educacao_cidades(cidades, ano_censo, ano_ideb)


@mcp.tool(
    title="Evolução do IDEB entre ciclos",
    description=(
        "Evolução do IDEB do município entre ciclos, por etapa e rede: "
        "série completa, variação em pontos entre ciclos consecutivos e "
        "no período, com a cobertura de escolas com IDEB divulgado ao "
        "lado. Ciclo sem divulgação recusa a variação, nunca vira zero; "
        "sem ranking. Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("evolucao_ideb_cidade")
def evolucao_ideb_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    etapa: str = "",
    rede: str = "",
    ano_inicial: int = 0,
    ano_final: int = 0,
) -> dict[str, Any]:
    """Evolução do IDEB da cidade entre ciclos, com bloco `fonte`."""
    return consultas.evolucao_ideb_cidade(
        cidade, uf, codigo_ibge, etapa, rede, ano_inicial, ano_final
    )


@mcp.tool(
    title="Rendimento escolar da cidade",
    description=(
        "Aprovação, reprovação e abandono (%) do município por rede e "
        "etapa (anos iniciais, anos finais, ensino médio), com ano e "
        "denominador declarados e taxa de não resposta quando a fonte a "
        "traz. Taxa faltante sai sem o campo, nunca zero; sem ranking. "
        "Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("rendimento_escolar_cidade")
def rendimento_escolar_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    etapa: str = "",
    rede: str = "",
    ano: int = 0,
) -> dict[str, Any]:
    """Taxas de rendimento da cidade por rede e etapa, com bloco `fonte`."""
    return consultas.rendimento_escolar_cidade(
        cidade, uf, codigo_ibge, etapa, rede, ano
    )


@mcp.tool(
    title="Pressão por vagas na cidade",
    description=(
        "Onde a rede escolar da cidade está mais pressionada, por rede "
        "e etapa: alunos por turma/docente (razão pareada), tamanho "
        "médio/mediano, concentração e infraestrutura do grupo mais "
        "pressionado, com denominador explícito. Não promete vaga nem "
        "ordena por qualidade. Exige a base completa. Aceita "
        "formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("pressao_por_vagas_cidade")
def pressao_por_vagas_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
    ano_censo: int = 0,
) -> dict[str, Any]:
    """Pressão por vagas da cidade por rede e etapa, com bloco `fonte`."""
    return consultas.pressao_por_vagas_cidade(
        cidade, uf, codigo_ibge, rede, etapa, ano_censo
    )


@mcp.tool(
    title="Caminho do aluno na cidade",
    description=(
        "Onde a trajetória escolar aperta na cidade: funil de "
        "matrículas por etapa e rede, razão entre etapas bruta e "
        "ajustada pela duração, continuidade na mesma escola/rede, IDEB "
        "e rendimento com cobertura e cidades do mesmo porte, sem "
        "ranking. Não é coorte nem promessa de vaga. Exige a base "
        "completa. Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("caminho_do_aluno_cidade")
def caminho_do_aluno_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    ano_censo: int = 0,
) -> dict[str, Any]:
    """Caminho do aluno na cidade por etapa e rede, com bloco `fonte`."""
    return consultas.caminho_do_aluno_cidade(
        cidade, uf, codigo_ibge, rede, ano_censo
    )


@mcp.tool(
    title="Cobertura e metodologia",
    description=(
        "Estado do projeto, cobertura da base local (anos do Censo e do "
        "IDEB, registros, municípios), metodologia do pipeline e "
        "limitações declaradas (ENEM fora do MVP, sem endereço/bairro, "
        "sem ranking). Aceita formato='markdown' ou 'csv'."
    ),
    annotations=LEITURA,
)
@_com_formato("cobertura_e_metodologia")
def cobertura_e_metodologia() -> dict[str, Any]:
    """Cobertura, metodologia e limitações, com bloco `fonte`."""
    return consultas.cobertura_e_metodologia()


# ------------------------------------------------- painel visual (MCP App)


@mcp.resource(
    painel.URI_PAINEL,
    name="painel_da_cidade_visual",
    title="Painel visual da cidade",
    description=(
        "Painel interativo do raio-x da educação, dos itens "
        "essenciais e da inclusão e educação especial da cidade "
        "(MCP Apps): seletores de cidade/UF, rede e etapa, IDEB "
        "com ano e cobertura, infraestrutura e itens essenciais "
        "com percentual e denominador, agregados de educação "
        "especial com AEE e acessibilidade, e botão de copiar o "
        "cartão textual quando a resposta o traz. Lê os mesmos "
        "números das ferramentas raio_x_educacao_cidade, "
        "escolas_sem_itens_essenciais_cidade e "
        "inclusao_educacao_especial_cidade, sem calcular número "
        "novo; sem suporte ao painel, a resposta textual continua "
        "completa."
    ),
    mime_type=painel.MIME_PAINEL,
    meta=painel.META_RECURSO_PAINEL,
)
def painel_da_cidade() -> str:
    return painel.html_painel(__version__)


# ---------------------------------------------------------------- roteiros


@mcp.prompt(
    name="escolas_da_minha_cidade",
    title="Escolas da minha cidade",
    description="Escolas da cidade por rede e etapa, com ano e limites declarados.",
)
def roteiro_escolas_da_minha_cidade(cidade: str, uf: str = "") -> str:
    return roteiros.escolas_da_minha_cidade(cidade, uf)


@mcp.prompt(
    name="como_esta_a_educacao_da_minha_cidade",
    title="Como está a educação da minha cidade",
    description="IDEB da rede e infraestrutura, com contexto e sem ranking.",
)
def roteiro_como_esta_a_educacao(cidade: str, uf: str = "") -> str:
    return roteiros.como_esta_a_educacao_da_minha_cidade(cidade, uf)


@mcp.prompt(
    name="comparar_escolas_para_a_familia",
    title="Comparar escolas para a família",
    description=(
        "Duas escolas pelo nome, lado a lado sem ranking, com "
        "perguntas práticas para a visita."
    ),
)
def roteiro_comparar_escolas_familia(
    escola_a: str, escola_b: str, cidade: str = "", uf: str = ""
) -> str:
    return roteiros.comparar_escolas_da_familia(
        escola_a, escola_b, cidade, uf
    )


@mcp.prompt(
    name="escolas_que_avancaram_na_cidade",
    title="Escolas que avançaram na cidade",
    description=(
        "Histórias de melhoria do IDEB entre dois ciclos, com "
        "cobertura, denominador e roteiro para o conselho escolar."
    ),
)
def roteiro_escolas_que_avancaram(cidade: str, uf: str = "") -> str:
    return roteiros.escolas_que_avancaram_na_cidade(cidade, uf)


@mcp.prompt(
    name="escolas_sem_itens_essenciais_na_cidade",
    title="Escolas sem itens essenciais na cidade",
    description=(
        "Lista citável de escolas sem itens essenciais declarados, "
        "com denominador, cartão e roteiro de cobrança."
    ),
)
def roteiro_escolas_sem_itens_essenciais(
    cidade: str, uf: str = ""
) -> str:
    return roteiros.escolas_sem_itens_essenciais_na_cidade(cidade, uf)


@mcp.prompt(
    name="tamanho_das_turmas_na_cidade",
    title="Tamanho das turmas na cidade",
    description=(
        "Distribuição entre escolas da média de alunos por turma, "
        "com denominador, cartão e roteiro para famílias e conselho."
    ),
)
def roteiro_tamanho_das_turmas(cidade: str, uf: str = "") -> str:
    return roteiros.tamanho_das_turmas_na_cidade(cidade, uf)


@mcp.prompt(
    name="inclusao_educacao_especial_na_cidade",
    title="Inclusão e educação especial na cidade",
    description=(
        "Matrículas de educação especial, classe comum e exclusiva, "
        "AEE e acessibilidade, só agregados com denominador, cartão "
        "e roteiro para famílias e conselho."
    ),
)
def roteiro_inclusao(cidade: str, uf: str = "") -> str:
    return roteiros.inclusao_educacao_especial_na_cidade(cidade, uf)


@mcp.prompt(
    name="comparar_educacao_entre_cidades",
    title="Comparar a educação entre cidades",
    description="Duas cidades no mesmo ano e recorte, com o porte declarado.",
)
def roteiro_comparar_cidades(cidade_a: str, cidade_b: str, uf: str = "") -> str:
    return roteiros.comparar_educacao_entre_cidades(cidade_a, cidade_b, uf)


# ---------------------------------------------------------------- HTTP e execução


def _caminho_base() -> Path | None:
    return Config.do_ambiente().caminho_base


@mcp.custom_route("/health", methods=["GET"])
async def saude(request: Any) -> Any:
    """Saúde do processo no modo HTTP, aberta mesmo com proteção.

    Devolve só status, versão, se a base de escolas está no lugar e
    se o processo está em modo demonstração — nunca caminho, token,
    segredo, nome de usuário ou sessão. Quem não quer nem isso
    exposto restringe a rota no proxy. Na demonstração, a rota fica
    fora do limite de taxa e do teto mensal.
    """
    from starlette.responses import JSONResponse

    configurada = _caminho_base()
    base_disponivel = (
        configurada.is_file()
        if configurada is not None
        else consultas.DESTINO_PADRAO.is_file()
        or consultas.base_leve.cache_valido() is not None
    )
    return JSONResponse(
        {
            "status": "ok",
            "versao": __version__,
            "base_disponivel": base_disponivel,
            "demonstracao": demonstracao.Demonstracao.do_ambiente().ativa,
        },
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _rodar_http(
    host: str,
    porta: int,
    caminho: str,
    demo: demonstracao.Demonstracao | None = None,
) -> None:
    import uvicorn
    from mcp.server.transport_security import TransportSecuritySettings

    try:
        demo = demo or demonstracao.Demonstracao.do_ambiente()
        protecao = servidor_http.Protecao.do_ambiente()
        servidor_http.verificar_exposicao(host, protecao, demo)
        if demo.ativa:
            # Somente leitura de verdade: base leve já provisionada
            # por quem opera (configurada ou em cache válido) e
            # nenhum download disparado por quem chama, mesmo se o
            # cache sumir com o processo no ar.
            configurada = _caminho_base()
            demonstracao.validar_base_demonstracao(
                configurada
                if configurada is not None
                else consultas.base_leve.cache_valido()
            )
            os.environ[consultas.base_leve.ENV_ATIVADA] = "0"
    except (
        servidor_http.ConfiguracaoInvalida,
        demonstracao.ConfiguracaoDemonstracaoInvalida,
    ) as exc:
        raise SystemExit(f"Erro de configuração: {exc}") from None
    for aviso in protecao.avisos_de_forca():
        print(f"Aviso: {aviso}", file=sys.stderr)

    hosts = servidor_http.hosts_permitidos_do_ambiente()
    seguranca = None
    if hosts:
        seguranca = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=hosts,
            allowed_origins=[f"https://{h}" for h in hosts]
            + ["https://claude.ai"],
        )
    aviso_hosts = servidor_http.aviso_hosts_permitidos(host, hosts)
    if aviso_hosts:
        print(aviso_hosts, file=sys.stderr)

    servidor_http.instalar_filtro_segredos_log()
    app, caminho_efetivo = servidor_http.criar_app(
        mcp,
        host=host,
        caminho_base=caminho,
        protecao=protecao,
        transport_security=seguranca,
        demonstracao=demo,
    )
    exibido = (
        caminho_efetivo.replace(protecao.segredo, "<MCP_SEGREDO_URL>")
        if protecao.segredo
        else caminho_efetivo
    )
    protecoes = []
    if protecao.tokens_por_usuario:
        protecoes.append(
            f"token por usuário ({len(protecao.tokens_por_usuario)} nomeados)"
        )
    if protecao.token:
        protecoes.append("token compartilhado")
    if protecao.oauth:
        protecoes.append("OAuth (resource server, emissor externo)")
    if protecao.segredo:
        protecoes.append("caminho secreto")
    if demo.ativa:
        protecoes.append(
            "demonstração pública somente leitura sobre a base leve, "
            f"limite de {demo.limite_por_minuto}/min por origem e "
            f"teto de {demo.teto_mensal} requisições/mês"
        )
    print(
        f"MCP em http://{host}:{porta}{exibido}"
        + (f" ({', '.join(protecoes)})" if protecoes else " (sem autenticação)"),
        file=sys.stderr,
    )
    # Sem log de acesso quando há caminho secreto, para o segredo não ir
    # parar nos logs do processo, nem na demonstração, para endereço de
    # visitante não virar registro. Logs de proxy são de quem opera.
    uvicorn.run(
        app,
        host=host,
        port=porta,
        access_log=not protecao.segredo and not demo.ativa,
        log_level="info",
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="escola-da-minha-cidade-mcp",
        description="Servidor MCP das escolas e do IDEB da cidade (INEP).",
    )
    parser.add_argument(
        "--transporte",
        choices=["stdio", "http"],
        default=None,
        help=(
            "stdio (padrão, clientes locais) ou http (streamable-http "
            "protegido; ver MCP_TOKEN, MCP_TOKENS_POR_USUARIO, "
            "MCP_SEGREDO_URL e MCP_OAUTH_ISSUER/MCP_OAUTH_RESOURCE)."
        ),
    )
    parser.add_argument(
        "--host",
        default=None,
        help="Endereço do modo HTTP (padrão MCP_HOST ou 127.0.0.1).",
    )
    parser.add_argument(
        "--porta",
        type=int,
        default=None,
        help="Porta do modo HTTP (padrão PORT, MCP_PORT ou 8000).",
    )
    parser.add_argument(
        "--caminho",
        default=None,
        help="Caminho do endpoint MCP no modo HTTP (padrão MCP_HTTP_PATH ou /mcp).",
    )
    args = parser.parse_args(argv)
    config = Config.do_ambiente()
    transporte = args.transporte or config.transporte
    try:
        demo = demonstracao.Demonstracao.do_ambiente()
    except demonstracao.ConfiguracaoDemonstracaoInvalida as exc:
        raise SystemExit(f"Erro de configuração: {exc}") from None
    if demo.ativa and transporte != "http":
        raise SystemExit(
            f"Erro de configuração: {demonstracao.ENV_DEMONSTRACAO}=1 "
            "é o modo demonstração do transporte HTTP; defina também "
            "MCP_TRANSPORT=http (ou --transporte http). O stdio local "
            "continua gratuito e completo, sem demonstração."
        )
    if transporte == "http":
        _rodar_http(
            host=args.host or config.host,
            porta=args.porta or config.porta,
            caminho=args.caminho or config.caminho_http,
            demo=demo,
        )
        return
    if transporte != "stdio":
        print(
            f"Transporte desconhecido: {transporte!r}. Use 'stdio' ou 'http'.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
