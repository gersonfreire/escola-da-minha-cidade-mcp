# Changelog

Todas as mudanças relevantes deste projeto são registradas aqui, no
formato [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/), e o
versionamento segue o [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [0.17.0] - 2027-01-01

### Adicionado

- Ferramenta `inclusao_educacao_especial_cidade` (#12): matrículas de educação especial e
  atendimento educacional especializado (AEE) só em agregados
  por cidade, rede e etapa do Censo mais recente, com filtro de
  rede/etapa — total, classe comum e classe exclusiva com
  percentual sobre o pareado e diferença declarada, escolas com
  alguma matrícula de educação especial, AEE
  oferecido/não oferecido/sem informação (também entre as
  escolas com alguma matrícula de educação especial), docentes
  de educação especial e alunos por docente pareado, e contexto
  de acessibilidade declarada (sala de recursos
  multifuncionais, classe especial exclusiva, material
  pedagógico para educação especial, banheiro acessível,
  rampas, elevador, pisos táteis, vão livre, corrimão e
  sinalização), sempre com denominador pareado, cobertura de
  declaração com limiar de 50% e ausência nunca virando zero.
  Colunas novas validadas no dicionário oficial do Censo 2025
  (`QT_MAT_ESP` e recortes por classe/etapa, `QT_DOC_ESP`,
  `TP_AEE`, `IN_SALA_ATENDIMENTO_ESPECIAL`,
  `IN_ESPECIAL_EXCLUSIVA`, `IN_MATERIAL_PED_EDU_ESP`); valor
  inválido de `TP_AEE` vira faltante contado e base completa
  anterior pede atualização com instrução, sem estimar. Sem
  identificar aluno ou escola, sem diagnóstico, lista de
  escolas "inclusivas" nem recomendação de matrícula; AEE
  declarado não garante vaga nem atendimento. Cartão
  compartilhável de até 700 caracteres, roteiro de perguntas
  para famílias e conselho (fato da fonte, lacuna da fonte,
  documento a pedir e pergunta sugerida), evolução entre anos
  do Censo acumulados na base completa (com um ano só ou na
  base leve, a ausência é declarada), cruzamento sugerido pelo
  código IBGE e exportação Markdown/CSV com fonte e
  parcialidade. Na base leve, os números vivem só nos
  agregados por município/rede/etapa de `escolas_municipio`
  (colunas `incl_*` pareadas) — matrículas de educação especial
  por escola não entram no diretório `escolas_busca`, que ganha
  apenas os três indicadores de contexto declarados; asset
  leve anterior declara a parcialidade, mantém universo,
  denominador e contexto de acessibilidade já agregado e não
  estima número de inclusão. Conferido sobre a base completa
  real gerada do Censo 2025 oficial e sobre a base leve gerada
  dela (Vitória/ES: 180 escolas, 178 declararam, 5.307
  matrículas de educação especial, 6,8% das 77.662 pareadas,
  classe comum 99,7%, 166 escolas com alguma, AEE oferecido em
  102 e não oferecido em 64 delas; Serra/ES: 231 escolas, 230
  declararam, 8.317 matrículas, 6,8% das 122.802 pareadas,
  classe comum 99,9%, 225 com alguma, AEE em 111/114; São
  Paulo/SP: 7.310 escolas, 7.187 declararam, 76.673
  matrículas, 3,1% das 2.512.355 pareadas, classe comum
  96,7%, 5.422 com alguma, AEE em 1.133/4.289; resumo, por
  rede, por etapa e cartão idênticos nas duas bases; asset
  leve novo de 29.091.351 bytes, contra 26.224.969 do
  anterior). O asset leve novo precisa acompanhar esta
  release, gerado pelo workflow "Base leve da release".
- Painel visual da cidade como MCP App (#14), no padrão do Preço na Bomba: recurso `ui://`
  autocontido, sem recurso externo nem rastreamento, ligado
  por `_meta.ui.resourceUri` ao raio-x, aos itens essenciais e
  à inclusão. Seletores de cidade/UF/rede/etapa chamam as
  próprias ferramentas; o painel exibe IDEB com ano e
  cobertura, infraestrutura e itens essenciais com percentual
  e denominador e os agregados de inclusão, sem calcular
  número novo, com fonte, período, denominador, parcialidade
  e limites visíveis, estado vazio honesto, acessibilidade
  (rótulos, foco visível, `aria-live`, tema claro/escuro) e
  botão que copia o cartão textual exatamente como veio.
  Fallback textual completo: cliente sem MCP Apps recebe a
  mesma resposta em texto/JSON e a exportação Markdown/CSV.
  Sem ranking nem recomendação e ausência de IDEB divulgado
  nunca como zero. Limitação declarada: painel ainda não
  provado em cliente MCP Apps real; testado offline (registro,
  documento, fallback e renderização com respostas da fixture).
- Dezessete ferramentas no total e um oitavo roteiro pronto.

## [0.16.0] - 2027-01-01

### Adicionado

- Ferramenta `tamanho_das_turmas_cidade` (#15): distribuição entre
  escolas em atividade da média de alunos por turma de cada escola (matrículas totais / turmas
  declaradas da educação básica inteira), com mediana, percentis
  25/75, razão pareada e faixas declaradas (até 15, mais de 15 a
  20, 20 a 25, 25 a 30, 30 a 35 e acima de 35 — escolas e
  matrículas por faixa, com denominador), por rede e por etapa
  (filtro de rede/etapa opcional), sempre com denominador —
  universo, escolas no cálculo, fora do cálculo por motivo e
  cobertura com limiar declarado de 50% e alerta abaixo dele.
  A unidade é a escola: não é o tamanho de cada turma nem a turma
  de um aluno, e turmas na fonte são totais da escola, não por
  etapa nem por turno — por etapa vai a média total das escolas
  que a oferecem, rotulada como tal, sem tamanho de turma da
  etapa inventado. Ausência nunca vira zero, sem ranking de
  qualidade nem recomendação de matrícula, matrícula por turma
  não é vaga livre, sem endereço/bairro na fonte e ENEM por
  escola não divulgado desde 2015. Termina com
  `cartao_compartilhavel` de até 700 caracteres (cidade, ano do
  Censo, mediana, razão pareada, faixas, limites e fonte),
  roteiro de perguntas para famílias e conselho escolar (fato da
  fonte, lacuna da fonte, documento a pedir e pergunta
  sugerida), evolução entre anos do Censo acumulados na base
  completa no mesmo recorte (com um ano só ou na base leve, a
  ausência é declarada), cruzamento sugerido com os projetos
  irmãos pelo código IBGE e exportação Markdown/CSV com fonte e
  parcialidade. Responde na base leve com as matrículas e turmas
  por escola que o diretório `escolas_busca` já traz desde a
  comparação de escolas, sem coluna nova e com os mesmos números
  da completa — conferido sobre a base completa real e sobre a
  base leve gerada dela (Vitória/ES: 180 escolas, mediana de
  22,12 alunos por turma entre escolas; Serra/ES: 231 escolas,
  mediana de 21,64; São Paulo/SP: 7.310 escolas, mediana de
  12,77; resumo, faixas, por rede e por etapa idênticos nas duas
  bases, asset sem coluna nova, mesmo tamanho da edição
  anterior); asset leve anterior declara a parcialidade, mantém
  denominador, por rede e por etapa a partir do agregado por
  município e não estima distribuição nenhuma a partir dele.
  Dezesseis ferramentas no total e um sétimo roteiro pronto
  ("Tamanho das turmas na cidade").

## [0.15.0] - 2026-12-31

### Adicionado

- Modo demonstração pública somente leitura (#13), decisão
  registrada em `docs/demonstracao.md`: código pronto e testado,
  **nenhum endpoint hospedado e nenhum custo contratado** —
  hospedar exige decisão nova, com provedor, valor e teto mensal
  aprovados antes (teto autorizado nesta etapa: R$ 0/mês). Com
  `MCP_DEMONSTRACAO=1` no transporte HTTP, o endpoint fica sem
  chave, conta ou cadastro (incompatível com token, caminho
  secreto e OAuth, combinação recusada na inicialização), somente
  leitura sobre a base leve pré-provisionada — recusa iniciar sem
  ela ou sobre a base completa, e nenhuma chamada de visitante
  baixa base nem escreve em disco —, com limite de 30
  requisições/minuto por origem e teto de 50.000 requisições/mês
  no próprio processo (`429` com `Retry-After`; configuráveis,
  nunca ilimitados), corpo de até 256 KiB, no máximo 100 sessões,
  `/health` aberto fora dos tetos declarando o modo, origem só
  como resumo em memória e sem log de acesso do processo.
  Ferramenta que exige a base completa declara a parcialidade e
  toda resposta traz o campo `demonstracao` com os limites e o
  caminho para a instalação local completa, sem disponibilidade
  garantida e sem pedido de estrela. O stdio local continua
  gratuito, completo e sem tetos. Portal da Transparência fora
  desta frente, com o motivo registrado na decisão.

## [0.14.0] - 2026-12-31

### Adicionado

- Ferramenta `escolas_sem_itens_essenciais_cidade` (#11): lista
  citável para cobrar a secretaria e o conselho das escolas em
  atividade da cidade sem itens essenciais declarados no Censo mais
  recente, por rede e etapa (filtro de rede/etapa/item opcional).
  Lista declarada de itens — biblioteca, laboratório de
  informática, laboratório de ciências, quadra de esportes, acesso
  à internet, internet banda larga, água potável, banheiro
  acessível e acessibilidade (algum recurso listado, derivado do
  campo "sem nenhum recurso de acessibilidade listado") —, cada
  item com definição, universo, escolas que declararam, com/sem o
  item, sem declaração, cobertura de declaração percentual com
  limiar declarado de 50% e alerta abaixo dele, percentual sem o
  item entre as que declararam, e quebra por rede e por etapa.
  Escola que declarou não ter vai separada da sem declaração —
  ausência de declaração nunca vira "não tem" —, em ordem
  alfabética neutra, sem ranking de qualidade nem recomendação de
  matrícula. Termina com `cartao_compartilhavel` (cidade, ano do
  Censo, denominador por item, limites — ENEM por escola não
  divulgado desde 2015, sem endereço/distância, internet declarada
  não diz se é para alunos e sala de leitura não consta nesta
  base —, fonte INEP e links do projeto e da vitrine), roteiro de
  cobrança cidadã para secretaria/conselho (fato da fonte, lacuna
  da fonte, documento a pedir e pergunta sugerida), cruzamento
  sugerido com os projetos irmãos pelo código IBGE e exportação
  Markdown/CSV com fonte e parcialidade. Responde na base leve com
  a infraestrutura declarada por escola que o diretório
  `escolas_busca` já traz desde a comparação de escolas, sem
  coluna nova e com os mesmos números da completa; asset leve
  anterior declara a parcialidade, mantém denominador, por rede e
  por etapa a partir do agregado por município e não nomeia escola
  nenhuma a partir dele. Quinze ferramentas no total e um sexto
  roteiro pronto ("Escolas sem itens essenciais na cidade").

## [0.13.0] - 2026-12-30

### Adicionado

- Ferramenta `escolas_que_avancaram_cidade` (#10): escolas da
  cidade com maior avanço de IDEB entre os dois ciclos mais
  recentes com divulgação, por etapa (anos iniciais, anos finais e
  ensino médio, ou a etapa pedida) e rede, e as escolas com queda
  listadas com o mesmo cuidado, sem linguagem de culpa — ordenadas
  só pela variação em pontos, sem ranking de qualidade e sem
  recomendação de matrícula. Denominador explícito em cada etapa:
  universo (escolas em atividade no Censo mais recente, com
  matrículas declaradas na etapa), comparáveis (IDEB divulgado nos
  dois ciclos), excluídas e o motivo de cada exclusão (sem IDEB no
  ciclo anterior, sem IDEB no ciclo atual ou sem IDEB nos dois;
  ausência nunca vira zero nem queda e IDEB de outro ciclo não
  substitui o faltante), cobertura percentual com limiar declarado
  de 50% e alerta — com parcialidade declarada na resposta e na
  exportação — quando fica abaixo dele, além de contagens de
  avanço, queda e estabilidade, percentual que avançou entre as
  comparáveis e variação mediana. Ao lado de cada escola vão
  rendimento do município/rede rotulado como agregado (nunca a taxa
  da escola), infraestrutura resumida declarada e o movimento da
  rede no município entre os mesmos dois ciclos, com variação da
  rede recusada e motivada quando falta divulgação num dos ciclos,
  para separar avanço da escola de movimento geral. Termina com
  `cartao_compartilhavel` (cidade, etapa, ciclos comparados,
  cobertura, limites — ENEM por escola não divulgado desde 2015,
  sem endereço/distância, IDEB bienal com ano explícito —, fonte
  INEP e links do projeto e da vitrine), roteiro de perguntas para
  o conselho escolar e a sociedade civil entenderem o avanço, não
  só celebrá-lo (fato da fonte, lacuna da fonte e pergunta
  sugerida: cobertura, participação e contexto, rendimento e
  fluxo, infraestrutura, queda sem culpa, sustentabilidade e
  transparência), cruzamento sugerido com os projetos irmãos pelo
  código IBGE e exportação Markdown/CSV com fonte e parcialidade.
  Quatorze ferramentas no total e um quinto roteiro pronto
  ("Escolas que avançaram na cidade").
- Diretório leve `escolas_busca` ampliado com o IDEB divulgado no
  ciclo anterior ao mais recente de cada escola/etapa (com o ano),
  para as escolas que avançaram responderem na base leve com os
  mesmos números da completa. Asset anterior, sem essas colunas,
  continua válido: a ferramenta declara a parcialidade, mantém
  denominador conhecido e contexto da rede, e não calcula avanço
  nenhum a partir do agregado; o asset ampliado vai anexado a
  esta release pelo processo da base leve (workflow "Base leve
  da release" ou passo manual equivalente), com
  `escolas-leve.db.gz` + `escolas-leve.json` acompanhando cada
  release nova.

## [0.12.0] - 2026-12-30

### Adicionado

- Ferramenta `comparar_escolas_da_familia` (#9): comparar de 2 a 5
  escolas pelo nome, com cidade/UF na entrada
  (`"Escola Municipal Alfa, Vitória/ES"`, também com `—`, `|`, `-` ou
  parênteses, cidade/UF padrão na chamada ou código INEP) para
  desambiguar homônimas. Nome ambíguo devolve as candidatas com
  cidade/UF/rede e nenhuma escola é escolhida sozinha — a comparação
  não é montada com escola trocada; nome sem candidata e escola
  paralisada/extinta são ditos assim. Quadro lado a lado na ordem
  informada, sem ranking de qualidade e sem recomendação de
  matrícula: rede, etapas, matrículas, IDEB por etapa com ano e
  cobertura do município (ausência de IDEB explicada, nunca zero),
  rendimento do município/rede rotulado como agregado,
  infraestrutura declarada por item (tem / não tem declarado / sem
  informação), pressão por alunos por turma/docente (totais da
  escola, não é vaga) e contexto da rede, cada indicador com ano,
  cobertura e faltantes — faltante nunca vira zero e o nível
  socioeconômico, que não consta na base, não é estimado. Diferença
  contra a primeira escola só quando comparável (mesmo recorte e,
  no IDEB/rendimento, mesmo ano); o restante recusa a diferença com
  o motivo. Termina com perguntas práticas para visitar cada escola
  separando fato da fonte, lacuna da fonte e pergunta sugerida
  (biblioteca, laboratórios, quadra, internet, água e banheiros,
  acessibilidade, turmas e vagas, IDEB e aprendizagem, rendimento,
  etapas e continuidade, transporte, merenda e rotina), cartão
  textual compartilhável com escolas, anos das fontes, limites e
  links do projeto e da vitrine, e cruzamento sugerido com os
  projetos irmãos pelo código IBGE, sem um servidor chamar o outro.
  Exportação Markdown/CSV mantém fonte e limites. Treze ferramentas
  no total e um quarto roteiro pronto ("Comparar escolas para a
  família").
- Diretório leve `escolas_busca` ampliado com docentes, turmas e
  infraestrutura declarada por escola, para a comparação responder
  na base leve com os mesmos números da completa. Asset anterior,
  com o diretório mas sem essas colunas, continua válido: a
  comparação responde com o restante do quadro e declara
  infraestrutura e pressão indisponíveis nessa base (parcialidade
  declarada), sem estimar nada do agregado; o asset ampliado vai
  anexado a esta release pelo processo da base leve (workflow
  "Base leve da release" ou passo manual equivalente): como o
  cliente baixa da release mais recente, os dois assets
  (`escolas-leve.db.gz` e `escolas-leve.json`) precisam acompanhar
  cada release nova.

## [0.11.0] - 2026-12-29

### Adicionado

- Ferramenta `buscar_escola_por_nome` (#8): busca nacional pelo nome
  da escola, sem precisar saber a cidade — todos os termos do nome
  presentes sem acento nem caixa, só escolas em atividade no Censo
  mais recente da base, desambiguação por cidade/UF/rede e ficha
  simples em linguagem comum (rede, etapas derivadas de matrículas
  declaradas, matrículas, IDEB mais recente divulgado por etapa com o
  ano e rendimento do município/rede rotulado como agregado, nunca
  como taxa da escola). Faltante nunca vira zero: sem IDEB divulgado
  sai faltante com o motivo, taxa faltante sai sem o campo e matrícula
  não declarada continua faltante. Ordem por semelhança do nome e
  depois alfabética, com cidade/UF de cada resultado — nunca por
  qualidade e nenhuma escola escolhida no escuro quando o nome se
  repete. Doze ferramentas no total.
- Diretório leve de busca por nome na base leve (`escolas_busca`):
  escolas em atividade do Censo mais recente com nome normalizado,
  município/UF, rede, etapas e IDEB mais recente por etapa, para a
  busca responder na primeira consulta sem baixar o INEP (asset
  medido em ~24,9 MB na edição de 2025, contra ~16,5 MB sem o
  diretório; 180.540 escolas). A tabela é opcional na validação:
  asset antigo do formato 1 continua válido para as consultas de
  cidade e a busca por nome nele recusa com instrução, sem estimar
  resultado dos agregados. O asset com o diretório vai anexado a
  esta release, pelo mesmo processo da base leve (workflow
  "Base leve da release" ou passo manual equivalente): como o
  cliente baixa da release mais recente, os dois assets
  (`escolas-leve.db.gz` e `escolas-leve.json`) precisam acompanhar
  cada release nova.

## [0.10.0] - 2026-12-29

### Adicionado

- Base leve pré-agregada para a primeira consulta sem baixar o INEP
  (#7): sem base completa local, a primeira consulta de cidade baixa
  uma única vez o asset da release (`escolas-leve.db.gz`, ~16,5 MB na
  edição de 2025, contra ~840 MB do pipeline), confere o SHA-256
  contra o manifesto (`escolas-leve.json`), valida o SQLite e guarda
  em cache (`dados/escolas-leve.db`). Só agregados por
  município/rede/etapa — escolas em atividade agregadas, IDEB e taxas
  de rendimento por município e cobertura do IDEB agregada; nenhuma
  linha de escola nem microdado, faltante nunca vira zero. Resumo de
  escolas, IDEB, evolução, rendimento, infraestrutura, raio-x e
  comparação respondem com os mesmos números da base completa; lista
  nominal, ficha da escola, pressão por vagas e caminho do aluno
  exigem a base completa, com recusa declarada. A base completa tem
  precedência, toda resposta declara em `fonte.base` qual base
  respondeu e a edição dos dados, e falha de download é erro claro com
  o caminho manual. `ESCOLA_DA_MINHA_CIDADE_BASE_LEVE=0` desliga o
  download; comando `escola-da-minha-cidade-base-leve`
  (`gerar`/`baixar`) gera o asset de forma reproduzível para anexar à
  release (workflow manual de release desenhado em
  `docs/base-leve.md`). Desenho em `docs/base-leve.md`. Nesta
  release, `escolas-leve.db.gz` e `escolas-leve.json` vão anexados
  como assets, gerados da base completa real da edição de 2025.

## [0.9.0] - 2026-12-29

### Adicionado

- Ferramenta `pressao_por_vagas_cidade` (#5): onde a rede escolar da
  cidade está mais pressionada, por rede e etapa no mesmo ano do
  Censo — alunos por turma e por docente em razão pareada (só escolas
  que declararam os dois lados, com as fora do cálculo contadas),
  tamanho médio e mediano das escolas, percentual acima da mediana
  da cidade, concentração das matrículas no décimo de escolas
  maiores, infraestrutura básica do grupo no quartil superior de
  alunos por turma e evolução entre anos do Censo acumulados na base, com
  denominador explícito e sem-informação contada em todo percentual.
  Diferença entre redes só no mesmo ano e recorte; sem denominador, a
  diferença é recusada, sem campo de diferença e com o motivo. Sem
  ranking de qualidade, sem escola nomeada e sem promessa de vaga:
  matrícula por turma não é vaga livre, a fonte não informa fila de
  espera nem endereço/bairro e turmas/docentes são totais da escola,
  não por etapa.
- Ferramenta `caminho_do_aluno_cidade` (#6): onde a trajetória
  escolar aperta na cidade — funil de matrículas por etapa (creche,
  pré-escola, anos iniciais, anos finais e ensino médio) e rede,
  escolas que oferecem cada etapa, razão entre etapas consecutivas
  bruta e ajustada pela duração regular, continuidade na mesma
  escola e na mesma rede, ponto de maior aperto, IDEB e rendimento
  com cobertura e denominador, e comparação com cidades do mesmo
  porte na base local (matrículas totais declaradas entre metade e o
  dobro, mesmo ano, mediana das razões da faixa e ordem neutra), sem
  ranking. Matrícula por etapa não é coorte acompanhada nem vaga
  livre: migração entre cidades e redes, repetência e distorção
  idade-série distorcem a razão, e isso vai declarado; faltante
  nunca vira zero.

## [0.8.0] - 2026-12-28

### Adicionado

- OAuth 2.1 no modo HTTP, como *resource server* de um servidor de
  autorização externo (#4): `MCP_OAUTH_ISSUER` + `MCP_OAUTH_RESOURCE`
  ligam a validação de access token JWT (assinatura contra o JWKS do
  emissor, descoberto nos metadados dele ou em `MCP_OAUTH_JWKS_URL`,
  com cache e rotação de chave; `iss`, `aud`, `exp` e `sub` conferidos;
  só algoritmos assimétricos), os metadados do recurso protegido
  (RFC 9728) em `/.well-known/oauth-protected-resource`, o desafio
  `WWW-Authenticate` apontando para eles e escopos exigidos opcionais
  (`MCP_OAUTH_SCOPES`, 403 `insufficient_scope` quando faltam). Sem
  servidor de autorização, contas nem cobrança: OAuth é só
  autenticação, quem entra chama as mesmas nove ferramentas, convive
  com os tokens estáticos e o modo local/stdio continua gratuito e
  completo. Limites declarados: token opaco não é aceito (sem
  introspecção) e ainda não foi testado contra um provedor de
  identidade real nem em cliente MCP com fluxo OAuth completo;
  verificação por testes sem internet (`tests/test_oauth.py`). Detalhe
  em [docs/seguranca-http.md](docs/seguranca-http.md).

- Download automático das taxas de rendimento no
  `escola-da-minha-cidade-atualizar`, conferido contra o arquivo real
  da edição de 2025 (`tx_rend_municipios_2025.zip`, 32.853.597 bytes,
  5.571 municípios, 76.605 registros): leitura em fluxo do formato
  técnico (aba única, colunas `1/2/3_CAT_FUN_AI`, `_FUN_AF` e `_MED`),
  MD5 do arquivo que acompanha o ZIP conferido, volta ano a ano até a
  edição publicada, `--ano-rendimento` e `--rendimento-arquivo` para
  arquivo já baixado. O arquivo real não traz a taxa de não resposta;
  a ausência é declarada no relatório da carga e nas respostas, nunca
  inventada. A planilha reproduzida com uma aba por taxa continua
  aceita. Medição em
  [docs/validacao-taxas-rendimento.md](docs/validacao-taxas-rendimento.md).
- Validação real registrada em
  [docs/validacao-real-inep.md](docs/validacao-real-inep.md): Censo
  Escolar 2025 (214.192 escolas, zero descartes) e os seis arquivos do
  IDEB lidos dos downloads reais de 2025 (componentes
  `VL_INDICADOR_REND_<ano>` e
  `VL_NOTA_MEDIA_<ano>` confirmados), imagem pública no GHCR conferida
  sem autenticação (`latest` e `0.7.0`) e licença dos dados abertos
  do INEP confirmada (CC BY 4.0 pela Portaria INEP nº 496/2021, com
  citação da fonte). Testes contra a fonte real no marcador
  `fonte_real` (`pytest -m fonte_real`), fora da rodada normal.
- Badges no topo dos READMEs (PyPI, downloads, estrelas, licença e
  OpenSSF Scorecard) e seção "Onde o projeto aparece" / "Where this
  project is listed", com o registro oficial de servidores MCP, o
  Glama e o LightNow, e o aviso de que downloads e clones incluem
  automação e não são contagem de usuários.

### Corrigido

- Base local parcial só com as taxas de rendimento (carga
  `--sem-censo --sem-ideb` numa base nova) não é mais recusada como
  vazia: a ferramenta de rendimento responde sobre ela.

## [0.7.0] - 2026-12-27

### Adicionado

- Ferramenta `rendimento_escolar_cidade`: taxas oficiais de aprovação,
  reprovação e abandono do INEP em percentual, por município, rede
  (total, pública, federal, estadual, municipal e privada) e etapa
  (anos iniciais, anos finais e ensino médio), com ano e denominador
  declarados — o denominador é a matrícula com situação informada
  (aprovado + reprovado + abandono = 100%), com a taxa de não resposta
  ao lado quando a planilha a traz. Taxa faltante na fonte (`--`) sai
  sem o campo da taxa e com o motivo, nunca como zero; sem ranking
  entre redes ou cidades. Seção correspondente no
  `raio_x_educacao_cidade`, com falha parcial declarada quando a base
  ainda não tem as taxas, sem derrubar as outras seções.
- Ingestão das taxas no `escola-da-minha-cidade-atualizar`, a partir da
  planilha oficial por município (`--rendimento-arquivo`, com
  `--ano-rendimento` e `--sem-rendimento`): detecção defensiva de abas
  e colunas do cabeçalho agrupado, divergência abortando a carga,
  descartes contados por motivo, só localização total, publicação
  atômica preservando anos acumulados e base antiga sem a tabela nova
  respondendo com a instrução de como carregar. `cobertura_e_metodologia`
  passa a declarar anos e registros das taxas, o denominador, as
  exclusões da fonte (EJA e classe especial) e a taxa de não resposta
  como limite de leitura. Limite honesto registrado em
  [docs/validacao-taxas-rendimento.md](docs/validacao-taxas-rendimento.md):
  o download automático das taxas ainda não foi conferido contra o
  arquivo real, então a carga é pela planilha baixada da página do
  INEP; a fonte atual do pipeline (Censo + IDEB) não traz as taxas
  separadas, só o indicador de rendimento agregado do IDEB. A issue
  #2 segue aberta até o download automático ser ligado e conferido
  contra o arquivo real.

## [0.6.1] - 2026-12-27

### Adicionado

- Apoio pelo Patreon ativado: botão Sponsor do GitHub via
  `.github/FUNDING.yml` (`patreon: gersonamorim`) e link nos READMEs
  para <https://www.patreon.com/gersonamorim>. O apoio é voluntário e
  nenhuma funcionalidade depende dele; o servidor continua gratuito e
  completo para quem não apoiar.

## [0.6.0] - 2026-12-26

### Adicionado

- Modo HTTP protegido opcional (`MCP_TRANSPORT=http` ou
  `--transporte http`), espelhando o projeto irmão Preço na Bomba:
  transporte `streamable-http` stateless com resposta JSON, token por
  usuário (`MCP_TOKENS_POR_USUARIO`, um por pessoa, revogação
  individual, pedido de estrela contando por pessoa), token
  compartilhado (`MCP_TOKEN`) e/ou caminho secreto
  (`MCP_SEGREDO_URL`), cumulativos quando combinados. Fora da máquina
  local, o servidor se recusa a iniciar sem proteção, salvo dispensa
  explícita (`MCP_PERMITIR_SEM_AUTENTICACAO=1`). Validação de
  Host/Origin por `MCP_ALLOWED_HOSTS`, rota aberta `GET /health` só com
  status, versão e se a base está no lugar, máscara de credenciais e
  sessão nos logs e limites declarados (1.000 sessões, 30 minutos de
  ociosidade, corpo de até 4 MiB, 100 tokens nomeados; sem limite de
  taxa nem OAuth próprio, com o proxy declarado como o lugar disso).
  As oito ferramentas são só de leitura sobre a base local de quem
  opera. O stdio continua o padrão e responde igual. Documento em
  [docs/seguranca-http.md](docs/seguranca-http.md), com o plano de
  resposta a incidentes. Limite honesto: não testado numa conversa
  completa dentro de um cliente HTTP de verdade; verificação por testes
  sem internet sobre o app ASGI.

- Seção "Instalação e clientes" nos READMEs, com tabela de
  compatibilidade: Codex testado de verdade em 26/12/2026
  (codex-cli 0.164.0-alpha.9, configuração reconhecida e servidor
  habilitado) e consulta pelo protocolo MCP com o mesmo comando da
  configuração (versão 0.5.0 via `uvx`, 8 ferramentas, 3 roteiros e
  `cobertura_e_metodologia` respondendo sem base local, com instrução
  de geração e bloco `fonte`). Cursor e VS Code ganham configuração
  pronta, declarada como ainda não testada; conversa completa com o
  modelo e consulta sobre a base real seguem como limitação registrada.

## [0.5.0] - 2026-12-26

### Adicionado

- Imagem Docker no GHCR: a cada release, o workflow `docker.yml`
  constrói e publica `ghcr.io/gersonfreire/escola-da-minha-cidade-mcp`
  (amd64 e arm64, tags da versão e `latest`, ações fixadas por SHA de
  commit), no padrão dos projetos irmãos. A imagem é stdio (rode com
  `-i`, sem porta publicada), roda como usuário sem privilégios
  (uid 10001) e não embute a base de escolas: a base é gerada num
  volume com `escola-da-minha-cidade-atualizar --destino
  /dados/escolas.db` e o mesmo volume é montado ao subir o servidor,
  com os ZIPs do INEP em cache no volume. A primeira imagem sai
  nesta release.

## [0.4.0] - 2026-12-26

### Adicionado

- Ferramenta `evolucao_ideb_cidade`: evolução do IDEB do município
  entre ciclos, por etapa e rede — série completa no período pedido
  (filtros de etapa, rede e anos), variação em pontos entre ciclos
  consecutivos e entre o primeiro e o último ciclo com divulgação,
  sempre com a cobertura de escolas com IDEB divulgado ao lado, por
  etapa e ano e com denominador declarado. Ciclo sem divulgação
  recusa a variação daquele passo, sem campo de variação e com o
  motivo declarado, e nunca vira zero; os valores absolutos dos
  demais ciclos continuam na resposta. Sem ranking. Exportação
  Markdown/CSV, bloco `fonte` e `cruzamento_sugerido` no padrão das
  demais; o roteiro "Como está a educação da minha cidade" passa a
  usá-la para a evolução entre ciclos.

## [0.3.0] - 2026-12-26

### Adicionado

- Ferramenta `comparar_educacao_cidades`: compara de 2 a 5 cidades
  (código IBGE ou "Nome/UF") no mesmo ano de Censo e mesmo ano de
  IDEB, na ordem informada e sem ranking — escolas em atividade por
  rede e etapa, matrículas, docentes e turmas com o porte declarado
  (alerta quando o porte difere 10× ou mais), IDEB por etapa e rede
  com cobertura de escolas e infraestrutura com denominador
  explícito. Diferença contra a primeira cidade só quando os dois
  lados têm o valor no mesmo recorte; faltante, IDEB não divulgado ou
  percentual sem denominador recusam a diferença, sem campo de
  diferença e com o motivo declarado, mantendo os valores absolutos.
  Exportação Markdown/CSV, bloco `fonte` e `cruzamentos_sugeridos` por
  cidade no padrão das demais; o roteiro "Comparar a educação entre
  cidades" passa a usá-la.

## [0.2.0] - 2026-12-26

### Adicionado

- Ferramenta combinada `raio_x_educacao_cidade`: escolas em atividade
  por rede e etapa, matrículas, docentes e turmas (com alunos por turma
  e por docente e o método declarado), IDEB por etapa e rede com
  cobertura de escolas com IDEB divulgado e infraestrutura com
  denominador explícito, numa resposta só. Anos do Censo e do IDEB
  declarados lado a lado, sem ranking, faltante nunca vira zero; falha
  numa seção sai parcial com o motivo, sem derrubar as outras.
  Exportação Markdown/CSV, bloco `fonte` e `cruzamento_sugerido` no
  padrão das demais; o roteiro "Como está a educação da minha cidade"
  passa a usá-la.

## [0.1.0] - 2026-12-26

### Adicionado

- Estrutura inicial do repositório, espelhando os projetos irmãos
  (mcp-portal-transparencia, preco-na-bomba-mcp e siconfi-mcp), com
  README em português e inglês, roadmap priorizado e seção "Projetos
  irmãos" citando os quatro projetos.
- Relatório do spike de validação da fonte INEP em
  `docs/validacao-fonte-inep.md`: Censo Escolar 2025 e IDEB 2025 medidos
  nos arquivos oficiais; ENEM fora do MVP por falta de divulgação
  oficial agregada por escola/município.
- Servidor mínimo com a ferramenta `cobertura_e_metodologia`, que declara
  o estado do projeto, a fonte e as limitações, com bloco `fonte` na
  resposta.
- Pacote genérico dos projetos irmãos ligado: exportação Markdown/CSV
  (`formato`) com a fonte dentro do conteúdo e parcialidade sinalizada,
  pedido de estrela na quinta resposta com sucesso, uma vez por sessão
  (`ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA=0` desliga; exportação e erro
  não contam), `cruzamento_sugerido` estruturado nas respostas com
  município, pelo código IBGE, e 3 roteiros prontos com as ressalvas da
  fonte.
- Pipeline de ingestão (`escola-da-minha-cidade-atualizar`): baixa o
  Censo Escolar e os seis arquivos do IDEB da edição mais recente com
  retomada de download e nova tentativa, valida o schema de cada
  arquivo abortando a carga inteira em divergência, conta descartes por
  motivo e publica a base local SQLite de forma atômica, preservando
  os anos acumulados. Só agregados por escola/município; microdados de
  aluno nunca são baixados. Lista de 5.571 municípios do IBGE no
  pacote para resolver nome de cidade sem rede.
- Ferramentas do MVP sobre a base local: `escolas_da_cidade` (escolas
  em atividade por rede e etapa, ordem neutra), `ficha_da_escola`
  (código INEP ou nome+cidade, com série do IDEB), `ideb_da_cidade`
  (redes por etapa, série histórica e cobertura com denominador) e
  `infraestrutura_escolar` (percentual com denominador explícito);
  `cobertura_e_metodologia` passa a declarar a cobertura da base
  gerada. Faltante é dito como faltante, nunca zero; nenhum ranking de
  qualidade.
- Publicação preparada no padrão dos projetos irmãos: testes no GitHub
  Actions (Python 3.10 e 3.12, mais conferência do pacote), publicação
  no PyPI por trusted publishing com atestação de procedência (PEP 740)
  e SBOM SPDX anexado à release, ações fixadas por SHA de commit,
  Dependabot semanal e OpenSSF Scorecard. Primeira publicação no
  GitHub, no PyPI e no registro oficial de servidores MCP.

[Não lançado]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/compare/v0.17.0...HEAD
[0.17.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.17.0
[0.16.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.16.0
[0.15.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.15.0
[0.14.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.14.0
[0.13.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.13.0
[0.12.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.12.0
[0.11.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.11.0
[0.10.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.10.0
[0.9.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.9.0
[0.8.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.8.0
[0.7.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.7.0
[0.6.1]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.6.1
[0.6.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.6.0
[0.5.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.5.0
[0.4.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.4.0
[0.3.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.3.0
[0.2.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.2.0
[0.1.0]: https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/tag/v0.1.0
