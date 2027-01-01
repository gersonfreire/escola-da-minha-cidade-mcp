# Roadmap

Priorização por valor para o usuário × complexidade (1–5), no padrão dos
projetos irmãos. A fila é renumerada conforme os itens concluem.

## Fila

| Prioridade | Item | Tipo | Valor | Complexidade |
|---|---|---|---|---|
| 1 | Endpoint hospedado de demonstração, somente leitura (#13): código do modo demonstração pronto, testado e publicado na 0.15.0 (sem chave, base leve pré-provisionada, limite de 30/min por origem, teto de 50.000/mês, decisão em `docs/demonstracao.md`), **sem hospedagem nem custo contratado**; falta só a decisão de hospedar (provedor, valor e teto mensal em reais) | decisão/operação | 5/5 | 4/5 |

Inclusão e educação especial na cidade (#12, valor 5/5,
complexidade 3/5) e o painel visual da cidade como MCP App com
fallback textual (#14, valor 4/5, complexidade 3/5) foram
publicados na 0.17.0 — dezessete ferramentas e oito roteiros.
A release precisa anexar o asset leve novo com os agregados de
inclusão por município/rede/etapa (matrículas de educação
especial por escola fora do diretório leve), gerado pelo
workflow "Base leve da release"; as issues #12 e #14 só fecham
com a publicação completa. O painel ainda não foi provado em
cliente MCP Apps real — limitação declarada, com fallback
textual completo. Ver "Já feito".

O tamanho das turmas na cidade (#15, valor 5/5,
complexidade 3/5) foi publicado na 0.16.0 — dezesseis
ferramentas e sete roteiros, sem coluna nova na base leve
(matrículas e turmas por escola do diretório já bastavam).
Na priorização, a #15
empatou com a #12 em valor × complexidade e veio antes porque os
dados já estavam ingeridos e validados, enquanto a #12 exige
validar e ingerir colunas novas da fonte; a #14 tem valor menor
(4/5) e a #13 é decisão de hospedagem, não código. Ver "Já
feito".

O modo demonstração pública somente leitura (#13, valor
5/5, complexidade 4/5) foi publicado na 0.15.0 — código pronto e
testado, nenhum endpoint hospedado e nenhum custo contratado; a
hospedagem segue como decisão pendente na fila acima. Escolas sem
itens essenciais na cidade (#11, valor
5/5, complexidade 2/5) foram publicadas na 0.14.0 — quinze
ferramentas e seis roteiros, sem coluna nova na base leve (a
infraestrutura por escola do diretório já bastava) — ver
"Já feito". Escolas que mais avançaram na cidade
(#10, valor 5/5, complexidade 3/5) foram publicadas na 0.13.0,
com o diretório leve ampliado (IDEB dos dois ciclos mais recentes
por escola) acompanhando o asset dessa versão.

Pressão por vagas (#5) e caminho do aluno (#6) foram publicados na
0.9.0, a base leve (#7) na 0.10.0, a busca nacional por nome da
escola (#8) na 0.11.0, a comparação de escolas para a família
(#9) na 0.12.0, as escolas que mais avançaram na cidade (#10) na
0.13.0 e as escolas sem itens essenciais na cidade (#11) na
0.14.0, com o diretório leve ampliado acompanhando o asset de cada
versão, com `escolas-leve.db.gz` + `escolas-leve.json` anexados a
cada release (ver "Já feito"). O workflow "Base leve da release" (`.github/workflows/base-leve.yml`,
desenhado em `docs/base-leve.md`) está no repositório e automatiza a
geração e o anexo do asset a cada release nova — o cliente baixa da
release mais recente, então o anexo precisa se repetir a cada
versão, pelo workflow ou pelo passo manual equivalente.

## Fora do MVP, com motivo

- **ENEM por cidade/escola**: o INEP não divulga ENEM por escola desde
  2015 e não há arquivo oficial agregado; microdados de participante
  estão fora do desenho por regra do projeto. Volta como item de roadmap
  apenas se houver divulgação oficial agregada, com validação própria.
  Medição em [docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md).
- **Filtro por bairro / "perto de mim"**: a tabela de escola do Censo
  2025 não traz endereço, bairro nem CEP.

## Já feito

- Inclusão e educação especial na cidade (#12) e painel visual
  da cidade como MCP App (#14), publicados na 0.17.0:
  ferramenta `inclusao_educacao_especial_cidade` com matrículas
  de educação especial e atendimento educacional especializado
  (AEE) só em agregados por cidade, rede e etapa, com
  denominador pareado, cobertura de declaração, acessibilidade
  declarada, cartão compartilhável de até 700 caracteres e
  roteiro para famílias e conselho — sem identificar aluno ou
  escola, sem diagnóstico, lista de escolas "inclusivas" nem
  recomendação de matrícula; na base leve, os números vivem só
  nos agregados por município/rede/etapa e o asset anterior
  declara a parcialidade sem estimar número de inclusão. O
  painel lê o raio-x, os itens essenciais e a inclusão sem
  calcular número novo, com fonte, denominador e limites
  visíveis e fallback textual completo; ainda não provado em
  cliente MCP Apps real — limitação declarada. Dezessete
  ferramentas e oito roteiros prontos; o asset leve novo com os
  agregados de inclusão acompanha a release pelo workflow
  "Base leve da release".

- Tamanho das turmas na cidade (#15), publicado na 0.16.0:
  ferramenta
  `tamanho_das_turmas_cidade` (distribuição entre escolas em
  atividade da média de alunos por turma de cada escola —
  matrículas totais / turmas declaradas da educação básica
  inteira —, com mediana, percentis 25/75, razão pareada e
  faixas declaradas, por rede e etapa, com filtro de rede/etapa),
  denominador explícito em cada recorte (universo, escolas no
  cálculo, fora do cálculo por motivo e cobertura com limiar
  declarado de 50%), ausência nunca vira zero, sem ranking de
  qualidade nem recomendação de matrícula, cartão
  compartilhável de até 700 caracteres e roteiro de perguntas
  para famílias e conselho escolar (fato da fonte, lacuna da
  fonte, documento a pedir e pergunta sugerida). Evolução entre
  anos do Censo acumulados na base completa, no mesmo recorte;
  com um ano só ou na base leve, a ausência é declarada. Responde
  na base leve com as matrículas e turmas por escola que o
  diretório `escolas_busca` já traz desde a comparação de
  escolas, sem coluna nova; asset anterior declara a
  parcialidade, mantém o denominador do agregado por município
  e não estima distribuição nenhuma a partir dele. Limite
  honesto: a unidade é a escola — não é o tamanho de cada turma
  nem a turma de um aluno —, turmas são totais da escola, não
  por etapa nem por turno (por etapa vai a média total das
  escolas que a oferecem, sem tamanho de turma da etapa
  inventado), matrícula por turma não é vaga livre, sem
  endereço/distância e ENEM por escola não divulgado desde
  2015. A leitura foi conferida sobre a base completa real e
  sobre a base leve gerada dela (Vitória/ES, Serra/ES e São
  Paulo/SP com resumo, faixas, por rede e por etapa idênticos
  nas duas bases; asset sem coluna nova, mesmo tamanho da
  edição anterior).

- Modo demonstração pública somente leitura (#13), publicado na
  0.15.0: código pronto e testado, **nenhum endpoint hospedado e
  nenhum custo contratado** — hospedar exige decisão nova, com
  provedor, valor e teto mensal aprovados antes (teto autorizado
  nesta etapa: R$ 0/mês), decisão registrada em
  `docs/demonstracao.md`. Com `MCP_DEMONSTRACAO=1` no transporte
  HTTP, o endpoint fica sem chave, conta ou cadastro
  (incompatível com token, caminho secreto e OAuth, combinação
  recusada na inicialização), somente leitura sobre a base leve
  pré-provisionada — recusa iniciar sem ela ou sobre a base
  completa, e nenhuma chamada de visitante baixa base nem escreve
  em disco —, com limite de 30 requisições/minuto por origem e
  teto de 50.000 requisições/mês no próprio processo (`429` com
  `Retry-After`; configuráveis, nunca ilimitados), corpo de até
  256 KiB, no máximo 100 sessões, `/health` aberto fora dos tetos
  declarando o modo, origem só como resumo em memória e sem log
  de acesso do processo. Ferramenta que exige a base completa
  declara a parcialidade e toda resposta traz o campo
  `demonstracao` com os limites e o caminho para a instalação
  local completa, sem disponibilidade garantida e sem pedido de
  estrela. Quinze ferramentas e seis roteiros, sem ferramenta
  nova e sem coluna nova na base leve; o stdio local continua
  gratuito, completo e sem tetos. Limite honesto: não há URL
  pública para colar hoje — a primeira experiência continua sendo
  a instalação local com a base leve da release.

- Escolas sem itens essenciais na cidade (#11), publicado na
  0.14.0: ferramenta
  `escolas_sem_itens_essenciais_cidade` (lista citável para cobrar
  a secretaria e o conselho, por item da lista declarada —
  biblioteca, laboratórios, quadra, internet, banda larga, água
  potável, banheiro acessível e acessibilidade —, por rede e
  etapa, com filtro de rede/etapa/item), denominador explícito em
  cada item (universo, declararam, com/sem o item e sem
  declaração; ausência de declaração nunca vira "não tem"),
  cobertura de declaração com limiar declarado de 50% e alerta
  abaixo dele, quem declarou não ter separado de quem não
  declarou, ordem alfabética neutra, sem ranking de qualidade nem
  recomendação de matrícula, cartão compartilhável com
  denominador, limites e links, e roteiro de cobrança para
  secretaria/conselho (fato da fonte, lacuna da fonte, documento
  a pedir e pergunta sugerida). Responde na base leve com a
  infraestrutura declarada por escola que o diretório
  `escolas_busca` já traz desde a comparação de escolas, sem
  coluna nova; asset anterior declara a parcialidade, mantém o
  denominador do agregado por município e não nomeia escola
  nenhuma a partir dele. Limite honesto: item é o declarado no
  Censo — existência não diz estado nem uso, internet declarada
  não diz se é para alunos, sala de leitura não consta nesta
  base, sem endereço/distância e ENEM por escola não divulgado
  desde 2015. A leitura foi conferida sobre a base completa real
  e sobre a base leve gerada dela (Vitória/ES, Serra/ES e São
  Paulo/SP com itens e escolas listadas idênticos nas duas bases;
  asset sem coluna nova, mesmo tamanho da edição anterior).

- Escolas que mais avançaram na cidade (#10), publicado na 0.13.0:
  ferramenta `escolas_que_avancaram_cidade` (maior
  avanço de IDEB entre os dois ciclos mais recentes com
  divulgação, por etapa e rede, e quedas com o mesmo cuidado,
  ordenados só pela variação, sem ranking de qualidade nem
  recomendação de matrícula), denominador explícito (universo,
  comparáveis, excluídas e motivo; ausência nunca vira zero nem
  queda), cobertura com limiar declarado de 50% e alerta abaixo
  dele, rendimento do município/rede rotulado como agregado,
  infraestrutura declarada e movimento da rede no mesmo período ao
  lado de cada escola, cartão compartilhável com cobertura, limites
  e links, e roteiro de perguntas para o conselho escolar.
  Diretório leve `escolas_busca` ampliado com o IDEB do ciclo
  anterior por escola para responder na base leve; asset anterior
  declara a parcialidade e não calcula avanço do agregado. Limite
  honesto: o asset ampliado acompanha a release da 0.13.0 pelo
  processo da base leve; a leitura foi conferida sobre a base
  completa real e sobre a base leve gerada dela (Vitória/ES, São
  Paulo/SP e Serra/ES com seções idênticas nas duas bases, asset
  medido em ~26,2 MB).

- Comparar escolas pelo nome com roteiro de visita para famílias
  (#9), publicado na 0.12.0: ferramenta
  `comparar_escolas_da_familia` (2 a 5 escolas pelo nome, com
  cidade/UF na entrada ou código INEP para desambiguar; nome ambíguo
  devolve candidatas e nenhuma escola é escolhida sozinha), quadro
  lado a lado na ordem informada e sem ranking — IDEB por etapa com
  ano e cobertura do município, rendimento do município/rede
  rotulado como agregado, infraestrutura declarada, pressão por
  totais da escola e contexto da rede, cada indicador com ano,
  cobertura e faltantes, diferença só quando comparável —, perguntas
  práticas para a visita de cada escola separando fato da fonte,
  lacuna da fonte e pergunta sugerida, e cartão textual
  compartilhável com anos, limites e links. Diretório leve
  `escolas_busca` ampliado com docentes, turmas e infraestrutura por
  escola para a comparação responder na base leve; asset anterior
  declara infraestrutura e pressão indisponíveis nessa base, sem
  estimar nada. Limite honesto: o asset ampliado acompanha a
  release da 0.12.0 pelo processo da base leve.

- Busca nacional por nome da escola (#8), publicada na 0.11.0:
  ferramenta `buscar_escola_por_nome` (todos os termos do nome sem
  acento nem caixa, só escolas em atividade no Censo mais recente,
  desambiguação por cidade/UF/rede, ficha simples com rede, etapas,
  IDEB mais recente divulgado por etapa e rendimento do
  município/rede rotulado como agregado; faltante nunca vira zero,
  ordem por semelhança do nome, nunca por qualidade) e diretório leve
  `escolas_busca` na base leve (180.540 escolas em atividade na edição
  de 2025, asset medido em ~24,9 MB), com asset antigo sem o diretório
  seguindo válido para as consultas de cidade. Limite honesto: a
  busca sobre um asset antigo, sem o diretório, recusa com instrução
  e a base completa responde; o asset com o diretório acompanha a
  release da 0.11.0 pelo processo da base leve.

- Pressão por vagas (#5) e caminho do aluno (#6), publicados na
  0.9.0: ferramentas `pressao_por_vagas_cidade` (alunos
  por turma/docente em razão pareada, tamanho médio/mediano,
  percentual acima da mediana da cidade, concentração, infraestrutura
  do grupo mais pressionado e evolução entre anos acumulados, por
  rede e etapa no mesmo ano do Censo, denominador explícito e
  diferença entre redes recusada sem denominador) e
  `caminho_do_aluno_cidade` (funil de matrículas por etapa e rede,
  razão entre etapas bruta e ajustada pela duração, continuidade na
  mesma escola/rede, IDEB e rendimento com cobertura e comparação com
  cidades do mesmo porte na base local). Limites honestos: matrícula
  por turma não é vaga livre, matrícula por etapa não é coorte
  acompanhada, turmas/docentes são totais da escola e não por etapa,
  sem fila de espera nem endereço/bairro na fonte e sem ranking de
  qualidade.
- OAuth 2.1 como resource server no modo HTTP (#4), sem cobrança:
  validação de access token JWT de um servidor de autorização externo
  (`MCP_OAUTH_ISSUER` + `MCP_OAUTH_RESOURCE`, JWKS descoberto ou
  configurado, `iss`/`aud`/`exp`/`sub` e escopos opcionais conferidos,
  só algoritmos assimétricos), metadados do recurso protegido
  (RFC 9728) e desafio `WWW-Authenticate` apontando para eles,
  convivendo com os tokens estáticos. Nenhuma ferramenta depende de
  plano ou pagamento e o modo local/stdio segue gratuito e completo.
  Limites honestos: sem servidor de autorização nem contas neste
  projeto, token opaco não aceito (sem introspecção) e sem teste contra
  provedor de identidade real ou cliente MCP com fluxo OAuth completo —
  verificação por testes sem internet. Detalhe em
  [docs/seguranca-http.md](docs/seguranca-http.md).

- Taxas de rendimento escolar do INEP (#2): ferramenta
  `rendimento_escolar_cidade` (aprovação, reprovação e abandono em
  percentual por rede e etapa, ano e denominador declarados, taxa de
  não resposta quando a fonte a traz, faltante sem o campo e nunca
  zero, sem ranking) e seção no `raio_x_educacao_cidade` com falha
  parcial declarada. Download automático ligado no comando de
  atualização e conferido contra o arquivo real da edição de 2025
  (32,9 MB, 5.571 municípios, 76.605 registros, sem coluna de taxa de
  não resposta — ausência declarada), com leitura do formato técnico,
  MD5 conferido, divergência abortando a carga e anos acumulados
  preservados; `cobertura_e_metodologia` atualizada. Medição em
  [docs/validacao-taxas-rendimento.md](docs/validacao-taxas-rendimento.md).
- Validação real (#3): ingestão conferida contra os downloads reais do
  INEP (Censo Escolar 2025 com 214.192 escolas e zero descartes, os
  seis arquivos do IDEB e as taxas de rendimento; componentes do IDEB
  confirmados no arquivo real:
  `VL_INDICADOR_REND_<ano>` e `VL_NOTA_MEDIA_<ano>`), imagem pública
  no GHCR conferida sem autenticação e licença dos dados abertos do
  INEP confirmada (CC BY 4.0, Portaria nº 496/2021, com citação da
  fonte). Registro e limites em
  [docs/validacao-real-inep.md](docs/validacao-real-inep.md).

- Spike de validação da fonte INEP (arquivos reais do Censo Escolar 2025
  e do IDEB 2025), com o corte do ENEM registrado:
  [docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md).
- Estrutura inicial do repositório espelhando os projetos irmãos, com a
  seção "Projetos irmãos" citando os quatro projetos.
- Pacote genérico dos irmãos: exportação Markdown/CSV com fonte dentro
  do conteúdo e parcialidade sinalizada, pedido de estrela uma vez por
  sessão, `cruzamento_sugerido` nas respostas com município e 3 roteiros.
- Pipeline de ingestão + base local: download com retomada e nova
  tentativa, validação de schema abortando a carga em divergência,
  descartes contados por motivo, publicação atômica do SQLite
  preservando anos acumulados; só agregados por escola/município.
- MVP: 5 ferramentas (`escolas_da_cidade`, `ficha_da_escola`,
  `ideb_da_cidade`, `infraestrutura_escolar`,
  `cobertura_e_metodologia`) com os 3 roteiros, filtro de situação de
  funcionamento declarado, denominador explícito e faltante nunca
  virando zero.
- Raio-x da educação da cidade: ferramenta combinada
  `raio_x_educacao_cidade` (rede por rede/etapa, matrículas, docentes e
  turmas, IDEB por etapa×rede com cobertura, infraestrutura com
  denominador explícito), com falha parcial declarada por seção.
- Comparar cidades: ferramenta `comparar_educacao_cidades` (2 a 5
  cidades no mesmo ano de Censo e de IDEB, porte declarado, sem
  ranking; diferença contra a primeira cidade recusada, sem campo de
  diferença e com motivo, quando falta valor de um dos lados).
- Evolução entre ciclos do IDEB: ferramenta `evolucao_ideb_cidade`
  (série por etapa×rede, variação em pontos entre ciclos consecutivos
  e no período, cobertura de escolas com IDEB divulgado por ciclo com
  denominador declarado; ciclo sem divulgação recusa a variação, sem
  campo de variação e com motivo, nunca vira zero; sem ranking).
- 0.1.0 (26/12/2026): primeira publicação no GitHub, no PyPI e no
  registro oficial de servidores MCP, com testes no GitHub Actions,
  publicação por trusted publishing com atestação de procedência e
  SBOM, ações fixadas por SHA de commit, Dependabot semanal e OpenSSF
  Scorecard.
- 0.2.0 (26/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta combinada
  `raio_x_educacao_cidade`.
- 0.3.0 (26/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta
  `comparar_educacao_cidades`.
- 0.4.0 (26/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta
  `evolucao_ideb_cidade`.
- Imagem Docker no GHCR: workflow `docker.yml` espelhando os irmãos
  (amd64 e arm64 a cada release, ações fixadas por SHA de commit),
  imagem stdio sem base embutida, base gerada/montada em volume em
  `/dados` com cache dos ZIPs do INEP no mesmo volume.
- 0.5.0 (26/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a primeira imagem Docker no GHCR.
- Clientes MCP testados de verdade (26/12/2026): Codex (codex-cli 0.164.0-alpha.9) reconheceu a
  configuração publicada, e a consulta pelo protocolo MCP com o mesmo
  comando listou as 8 ferramentas e os 3 roteiros e respondeu
  `cobertura_e_metodologia` sem base local, com instrução de geração e
  bloco `fonte`. Limitação registrada: conversa completa com o modelo
  não verificada em nenhum cliente, consulta sobre a base real não
  executada nesta etapa, e Cursor e VS Code com configuração pronta,
  ainda não testados.
- HTTP protegido: transporte
  `streamable-http` opcional espelhando o Preço na Bomba — token por
  usuário, token compartilhado e/ou caminho secreto cumulativos, recusa
  de exposição sem proteção fora da máquina local, validação de
  Host/Origin, `/health` aberta sem segredos, máscara de credenciais nos
  logs e limites declarados (sessões, ociosidade, corpo, tokens; sem
  limite de taxa nem OAuth próprio). Ferramentas só de leitura sobre a
  base local; stdio segue o padrão. Limite registrado: sem teste numa
  conversa completa dentro de um cliente HTTP de verdade.
- 0.6.0 (26/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com o modo HTTP protegido opcional e a
  seção de instalação e clientes testados.
- Apoio pelo Patreon ativado: botão Sponsor do GitHub via
  `.github/FUNDING.yml` (`patreon: gersonamorim`) e link nos READMEs
  para <https://www.patreon.com/gersonamorim>, com o registro de que o
  apoio é voluntário e nenhuma funcionalidade depende dele.
  Conferência pendente depois do commit na `main`: o botão Sponsor
  aparecer no repositório e levar à página.
- 0.6.1 (27/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com o apoio pelo Patreon ativado.
- 0.7.0 (27/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta
  `rendimento_escolar_cidade` (9 ferramentas). Limite honesto: o
  download automático das taxas ainda não está ligado — a carga é
  pela planilha oficial (`--rendimento-arquivo`) e a issue #2 segue
  aberta.
- 0.8.0 (28/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com OAuth 2.1 como resource server no
  modo HTTP sem cobrança (#4), o download automático das taxas de
  rendimento conferido contra o arquivo real da edição de 2025 (#2)
  e a validação real do Censo Escolar e do IDEB (#3) — issues #2, #3
  e #4 fechadas, fila vazia. O modo local/stdio segue gratuito e
  completo, com as nove ferramentas. Limite honesto: o OAuth ainda
  não foi testado contra um provedor de identidade real nem em
  cliente MCP com fluxo OAuth completo.
- 0.9.0 (29/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com as ferramentas
  `pressao_por_vagas_cidade` (#5) e `caminho_do_aluno_cidade` (#6)
  — onze ferramentas no total, fila vazia. Limites honestos:
  matrícula por turma não é vaga livre, matrícula por etapa não é
  coorte acompanhada, turmas/docentes são totais da escola e não
  por etapa, sem fila de espera nem endereço/bairro na fonte e sem
  ranking de qualidade.
- 0.10.0 (29/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a base leve pré-agregada (#7)
  anexada à release (`escolas-leve.db.gz`, ~16,5 MB, edição de
  2025, mais o manifesto `escolas-leve.json` com SHA-256): primeira
  consulta de cidade sem baixar o INEP, só agregados por
  município/rede/etapa, base completa com precedência e declaração
  em `fonte.base`. Limite honesto: o workflow de geração do asset
  ainda não está no repositório; o anexo é repetido a cada release,
  pelo workflow quando entrar ou pelo passo manual.
- 0.11.0 (29/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta
  `buscar_escola_por_nome` (#8) — doze ferramentas no total, fila
  vazia — e o diretório leve de busca `escolas_busca` na base leve
  (180.540 escolas em atividade na edição de 2025, asset medido em
  ~24,9 MB), com `escolas-leve.db.gz` + `escolas-leve.json`
  acompanhando a release pelo workflow "Base leve da release", já
  no repositório, ou pelo passo manual equivalente. Limites
  honestos: asset antigo sem o diretório segue válido para as
  consultas de cidade e a busca nele recusa com instrução; faltante
  nunca vira zero e a ordem é por semelhança do nome, nunca por
  qualidade.
- 0.12.0 (30/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta
  `comparar_escolas_da_familia` (#9) — treze ferramentas no total,
  fila vazia — e o diretório leve `escolas_busca` ampliado com
  docentes, turmas e infraestrutura declarada por escola, com
  `escolas-leve.db.gz` + `escolas-leve.json` acompanhando a release
  pelo workflow "Base leve da release" ou pelo passo manual
  equivalente. Limites honestos: nome ambíguo devolve candidatas e
  nenhuma escola é escolhida sozinha; sem ranking nem recomendação
  de matrícula; faltante nunca vira zero e a diferença só sai
  quando comparável; asset anterior sem as colunas novas declara
  infraestrutura e pressão indisponíveis nessa base.
- 0.13.0 (30/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta
  `escolas_que_avancaram_cidade` (#10) — quatorze ferramentas no
  total e cinco roteiros prontos, fila vazia — e o diretório leve
  `escolas_busca` ampliado com o IDEB dos dois ciclos mais recentes
  por escola, com `escolas-leve.db.gz` + `escolas-leve.json`
  acompanhando a release pelo workflow "Base leve da release" ou
  pelo passo manual equivalente. Limites honestos: avanço e queda
  ordenados só pela variação, sem ranking de qualidade nem
  recomendação de matrícula; denominador e cobertura explícitos,
  com alerta abaixo do limiar declarado; ausência de IDEB nunca
  vira zero nem queda; asset anterior sem as colunas novas declara
  a parcialidade e não calcula avanço do agregado.
- 0.14.0 (31/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta
  `escolas_sem_itens_essenciais_cidade` (#11) — quinze ferramentas
  no total e seis roteiros prontos, fila vazia —, sem coluna nova
  na base leve: a infraestrutura declarada por escola do diretório
  `escolas_busca` já bastava, e `escolas-leve.db.gz` +
  `escolas-leve.json` acompanham a release pelo workflow "Base
  leve da release" ou pelo passo manual equivalente. Limites
  honestos: item é o declarado no Censo — existência não diz
  estado nem uso, internet declarada não diz se é para alunos,
  sala de leitura não consta nesta base; ausência de declaração
  nunca vira "não tem", sem ranking de qualidade nem recomendação
  de matrícula, denominador e cobertura de declaração explícitos,
  com alerta abaixo do limiar declarado; asset anterior sem
  diretório declara a parcialidade, mantém o denominador do
  agregado e não nomeia escola nenhuma a partir dele.
- 0.15.0 (31/12/2026): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com o modo demonstração pública
  somente leitura (#13) — código pronto e testado, nenhum
  endpoint hospedado e nenhum custo contratado, hospedagem como
  decisão pendente —, quinze ferramentas e seis roteiros prontos,
  sem coluna nova na base leve: `escolas-leve.db.gz` +
  `escolas-leve.json` acompanham a release pelo workflow "Base
  leve da release" ou pelo passo manual equivalente, e o asset é
  também o que pré-provisiona uma futura demonstração. Limites
  honestos: sem chave, conta ou cadastro só no modo demonstração,
  somente leitura sobre a base leve pré-provisionada, limite de
  30 requisições/minuto por origem e teto de 50.000/mês no
  próprio processo, parcialidade declarada e campo `demonstracao`
  em toda resposta, sem disponibilidade garantida; o stdio local
  segue gratuito, completo e sem tetos.
- 0.16.0 (01/01/2027): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta
  `tamanho_das_turmas_cidade` (#15) — dezesseis ferramentas no
  total e sete roteiros prontos —, sem coluna nova na base leve:
  matrículas e turmas por escola do diretório `escolas_busca` já
  bastavam, e `escolas-leve.db.gz` + `escolas-leve.json` acompanham
  a release pelo workflow "Base leve da release" ou pelo passo
  manual equivalente. Limites honestos: a unidade é a escola —
  distribuição da média de alunos por turma de cada escola, não o
  tamanho de cada turma nem a turma de um aluno —, turmas são
  totais da escola, não por etapa nem por turno (por etapa vai a
  média total das escolas que a oferecem, rotulada como tal),
  ausência nunca vira zero, sem ranking de qualidade nem
  recomendação de matrícula, matrícula por turma não é vaga
  livre, denominador e cobertura explícitos, com alerta abaixo do
  limiar declarado; asset anterior sem diretório declara a
  parcialidade, mantém o denominador do agregado e não estima
  distribuição nenhuma a partir dele.
- 0.17.0 (01/01/2027): publicação no GitHub, no PyPI e no registro
  oficial de servidores MCP, com a ferramenta
  `inclusao_educacao_especial_cidade` (#12) e o painel visual da
  cidade como MCP App com fallback textual completo (#14) —
  dezessete ferramentas no total e oito roteiros prontos —, com
  coluna nova na base leve: os agregados de inclusão por
  município/rede/etapa (matrículas de educação especial por
  escola fora do diretório leve) exigem o asset leve novo,
  `escolas-leve.db.gz` + `escolas-leve.json`, gerado e anexado
  pelo workflow "Base leve da release" ou pelo passo manual
  equivalente. Limites honestos: agregados sem identificar aluno
  ou escola, sem diagnóstico, lista de escolas "inclusivas" nem
  recomendação de matrícula, AEE declarado não garante vaga nem
  atendimento, denominador pareado e cobertura explícitos,
  ausência nunca vira zero; asset anterior declara a
  parcialidade e não estima número de inclusão; painel ainda não
  provado em cliente MCP Apps real, com fallback textual
  completo.
