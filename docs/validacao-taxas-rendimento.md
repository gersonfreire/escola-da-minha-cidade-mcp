# Validação da fonte — Taxas de Rendimento Escolar (INEP)

Registro do spike da issue #2: taxas de aprovação, reprovação e
abandono por município, rede e etapa, na ferramenta
`rendimento_escolar_cidade` e na seção correspondente do
`raio_x_educacao_cidade`.

## O que a fonte é

O INEP publica anualmente as Taxas de Rendimento Escolar (aprovação,
reprovação e abandono) a partir da segunda etapa do Censo Escolar, a
Situação do Aluno, por município e por escola, por localização e
dependência administrativa, nos ensinos fundamental e médio:

<https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/indicadores-educacionais/taxas-de-rendimento-escolar>

As definições oficiais (documento do INEP sobre as taxas):

- Taxa de aprovação = APR / (APR + REP + ABA) × 100
- Taxa de reprovação = REP / (APR + REP + ABA) × 100
- Taxa de abandono = ABA / (APR + REP + ABA) × 100
- Taxa de não resposta = SIR / (APR + REP + ABA + SIR) × 100, onde SIR
  são as matrículas sem informação de situação final

Ou seja, o **denominador** das três taxas é a matrícula com situação
informada; a soma das três é 100% desse denominador, e a taxa de não
resposta é o limite de leitura: quanto maior, mais matrícula ficou
fora do denominador. As matrículas consideradas são as do ensino
fundamental, do ensino médio regular e do técnico integrado; EJA e
classe especial ficam fora do cálculo.

## Layout observado

Na planilha oficial por município (edição 2024, reproduzida em
publicação de secretaria municipal de educação com a fonte citada), o
layout é:

- Uma aba/seção por taxa (aprovação, reprovação, abandono), com título
  nas primeiras linhas citando as três taxas.
- Colunas de identificação: Ano, Região, UF, Código do Município,
  Nome do Município, Localização e Dependência Administrativa.
- Localização com linhas Total, Urbana e Rural; dependência com
  Total, Federal, Estadual, Municipal, Privada e Pública.
- Cabeçalho agrupado das etapas: Ensino Fundamental (Total, Anos
  Iniciais, Anos Finais, 1º a 9º ano) e Ensino Médio (Total, 1ª a 4ª
  série, Não Seriado).
- Valores em percentual com uma casa decimal e faltante como `--`
  (por exemplo, rede municipal sem ensino médio, ou etapa sem
  matrícula no recorte).

## O que foi implementado, e o limite honesto

A fonte atual do pipeline (Censo + IDEB) **não** traz as taxas: o
arquivo do IDEB traz só o indicador de rendimento agregado do índice,
não aprovação/reprovação/abandono separados. Por isso a ingestão nova
lê a planilha oficial das taxas por município com **detecção
defensiva de colunas**:

- Aba de cada taxa identificada pelo nome/título de forma única; aba
  faltante ou duplicada aborta a carga.
- Colunas de identificação e de etapa (anos iniciais, anos finais e
  ensino médio total) detectadas no cabeçalho agrupado, com as células
  mescladas propagadas; etapa ambígua ou ausente aborta a carga.
- Só localização Total entra; `--`, `-` e vazio são faltante, nunca
  zero; percentual fora de 0–100 é descartado e contado; descartes
  contados por motivo no relatório da carga.
- A taxa de não resposta entra quando a planilha a traz; sem ela, o
  relatório e a resposta declaram a ausência.
- Anos acumulados são preservados: carregar um ano novo substitui só
  aquele ano, e rodada sem arquivo preserva o que já está na base.
- Base antiga, sem a tabela nova, responde com a instrução de como
  carregar, sem inventar número; no raio-x, a seção sai parcial com o
  motivo, sem derrubar as outras.

**Limite registrado:** o download automático da planilha ainda não foi
ligado, porque a URL direta do arquivo não foi conferida contra o
arquivo real nesta rodada. A carga é a partir da planilha oficial
baixada da página do INEP:

```bash
escola-da-minha-cidade-atualizar --rendimento-arquivo <planilha.xlsx>
```

(`--ano-rendimento` quando o ano não estiver na planilha nem no nome
do arquivo; `--sem-rendimento` para não carregar nesta rodada.)
Conferir a URL e o arquivo real, medindo cobertura de municípios e
faltantes como no spike do Censo/IDEB, é o passo seguinte para ligar o
download com retomada no mesmo padrão dos demais arquivos.

## Fora do escopo, como registrado na issue

- Ranking de escolas ou cidades por reprovação/abandono.
- Microdados de aluno e qualquer recorte individual.
- Distorção idade-série nesta etapa.
- Taxas por escola: a ferramenta é por município, rede e etapa; a
  planilha por escola pode virar item próprio depois, reaproveitando a
  mesma detecção.
