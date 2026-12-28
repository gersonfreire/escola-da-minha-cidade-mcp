# Validação da fonte — Taxas de Rendimento Escolar (INEP)

Registro do spike da issue #2 e da conferência contra o arquivo real
(28/12/2026): taxas de aprovação, reprovação e abandono por município,
rede e etapa, na ferramenta `rendimento_escolar_cidade`, na seção
correspondente do `raio_x_educacao_cidade` e no download automático do
comando `escola-da-minha-cidade-atualizar`.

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

## Arquivo real medido (edição de 2025, 28/12/2026)

URL direta conferida e baixada pelo próprio pipeline
(`baixar_com_retomada`, com `Range`):

```text
https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/2025/tx_rend_municipios_2025.zip
```

- ZIP: 32.853.597 bytes, MD5 `daf5cf01af5ee4cf41b24c779e02106f`.
  Dentro: a planilha `tx_rend_municipios_2025.xlsx` (18.173.866 bytes),
  a mesma em `.ods` e `md5_tx_rend_municipios_2025.txt` com os MD5 das
  duas — o MD5 da planilha confere com o arquivo, e a ingestão passa a
  conferir esse `.txt` (divergência aborta a carga).
- O mesmo padrão de URL existe para 2023 (34.538.780 bytes) e 2024
  (34.487.202 bytes), conferidos por requisição parcial; o schema
  abaixo foi lido por inteiro só na edição de 2025. A edição do ano
  corrente (2026) ainda não existia na data da medição: o comando
  volta ano a ano até achar a edição publicada, como no Censo/IDEB.
- Download automático de ponta a ponta provado em 28/12/2026:
  `escola-da-minha-cidade-atualizar --sem-censo --sem-ideb` baixou a
  edição de 2025 (depois de não achar a de 2026), gerou a base só com
  as taxas e a ferramenta respondeu sobre ela (Vitória/ES, rede
  municipal, anos iniciais: aprovação 99,2%, reprovação 0,6%,
  abandono 0,2%).

### Layout e schema

Aba única (`MUNICIPIOS`), título nas primeiras linhas, cabeçalho de
apresentação agrupado (taxa → Ensino Fundamental/Ensino Médio →
Total, Anos Iniciais, Anos Finais, séries) e, na linha 9, o cabeçalho
técnico com 61 colunas:

- Identificação: `NU_ANO_CENSO`, `NO_REGIAO`, `SG_UF`, `CO_MUNICIPIO`,
  `NO_MUNICIPIO`, `NO_CATEGORIA` (localização: Total, Urbana, Rural) e
  `NO_DEPENDENCIA` (Total, Federal, Estadual, Municipal, Privada,
  Pública).
- Taxas por etapa: `1_CAT_FUN_AI`, `1_CAT_FUN_AF`, `1_CAT_MED`
  (aprovação), `2_CAT_*` (reprovação) e `3_CAT_*` (abandono). As
  colunas por série (`1_CAT_FUN_01` … `1_CAT_MED_NS`) existem no
  arquivo e ficam fora: a ferramenta é por etapa.
- Valores em percentual com uma casa decimal e faltante como `--`.
  **Não há coluna de taxa de não resposta** neste arquivo: o
  relatório da carga e as respostas declaram a ausência em vez de
  inventar o valor.
- Rodapé de fonte depois dos dados (1 linha), descartado e contado.

### Cobertura e descartes medidos (2025)

- 65.670 linhas depois do cabeçalho técnico; 5.571 municípios, 27 UFs.
- Só localização Total entra: 25.535 linhas gravadas × 3 etapas =
  **76.605 registros**; descartes: 40.134 de localização não total
  (Urbana/Rural) e 1 do rodapé. Nenhuma chave duplicada, nenhuma rede
  desconhecida, nenhum percentual fora de 0–100.
- Faltantes (`--`): 15.621 registros em cada uma das três taxas —
  anos iniciais 4.620, anos finais 4.370, ensino médio 6.631 — sempre
  as três juntas (recorte sem matrícula na etapa/rede, por exemplo
  rede municipal sem ensino médio). Faltante nunca vira zero.
- Onde as três taxas existem (60.984 recortes), a soma é 100% do
  denominador dentro do arredondamento da fonte (±0,3): nenhum
  recorte fora disso.

## O que foi implementado

- **Download automático ligado** no `escola-da-minha-cidade-atualizar`,
  no mesmo padrão do Censo/IDEB: retomada com `Range`, nova tentativa
  com espera, conferência de tamanho e do MD5 que acompanha o ZIP,
  validação de schema abortando a carga em divergência, descartes
  contados por motivo e publicação atômica preservando anos
  acumulados. Sem `--ano-rendimento`, tenta a edição mais recente e
  volta ano a ano; `--rendimento-arquivo` carrega um ZIP/planilha já
  baixado em vez de baixar; `--sem-rendimento` não carrega nesta
  rodada, preservando o acumulado.
- Leitura em fluxo do formato técnico (aba única, cabeçalho
  `NU_ANO_CENSO`/`1_CAT_*`): coluna técnica ausente aborta a carga.
  A planilha reproduzida com uma aba por taxa e cabeçalho agrupado
  (layout observado antes da conferência do arquivo real) continua
  aceita pela detecção defensiva de abas/colunas, incluindo a taxa de
  não resposta quando ela a traz.
- Base parcial só com as taxas (carga `--sem-censo --sem-ideb` numa
  base nova) é consultável pela ferramenta; base antiga, sem a tabela
  nova, responde com a instrução de como carregar, sem inventar
  número; no raio-x, a seção sai parcial com o motivo, sem derrubar
  as outras.
- Testes offline do formato técnico, do download automático com volta
  de ano (baixador falso) e dos formatos anteriores; testes contra o
  arquivo real ficam no marcador `fonte_real`
  (`pytest -m fonte_real`), fora da rodada normal.

## Limites que seguem declarados

- Schema lido por inteiro só na edição de 2025; 2023/2024 tiveram a
  existência conferida no mesmo padrão de URL, sem leitura completa.
  Edição futura com layout novo aborta a carga em vez de carregar
  pela metade — é o comportamento desenhado, e pede revisão do
  pipeline.
- Sem taxa de não resposta no arquivo por município: o limite de
  leitura do denominador é declarado, não medido.
- Taxas por escola não entram: a ferramenta é por município, rede e
  etapa; o arquivo por escola pode virar item próprio depois,
  reaproveitando a mesma leitura.

## Fora do escopo, como registrado na issue

- Ranking de escolas ou cidades por reprovação/abandono.
- Microdados de aluno e qualquer recorte individual.
- Distorção idade-série nesta etapa.
