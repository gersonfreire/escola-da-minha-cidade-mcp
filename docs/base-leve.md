# Base leve — primeira consulta sem baixar o INEP (issues #7, #8, #9, #10, #11 e #12)

## Problema

Antes da primeira resposta, era preciso rodar o pipeline completo e
baixar os arquivos pesados do INEP (Censo Escolar, IDEB e taxas de
rendimento somam cerca de 840 MB na edição de 2025). Para o público do
projeto — pai ou mãe pesquisando a escola da cidade — esse atrito mata
a primeira consulta.

## Desenho

Uma **base leve por município** é publicada como asset da
release (`escolas-leve.db.gz` + manifesto `escolas-leve.json`) e baixada
automaticamente, uma única vez, na primeira consulta que precisa de
base e não encontra a base completa local. O pipeline completo continua
existindo como opção para quem quer a base integral — e, quando
presente, **tem precedência** sobre a leve.

Precedência na resolução da base, nesta ordem:

1. caminho explícito ou `ESCOLA_DA_MINHA_CIDADE_BASE` (inexistente é
   erro do caminho apontado; não dispara download);
2. base completa em `dados/escolas.db`;
3. cache da base leve em `dados/escolas-leve.db` (ou
   `ESCOLA_DA_MINHA_CIDADE_BASE_LEVE_CACHE`), se válido;
4. download do manifesto e do asset da release mais recente, com
   SHA-256 conferido, validação do SQLite e publicação atômica no
   cache. Falha em qualquer passo é erro claro com o caminho manual —
   nenhum número é inventado e nenhum cache parcial fica para trás.

Toda resposta declara em `fonte.base` qual base respondeu (`completa`
ou `leve`) e as edições nela (anos do Censo, ano mais recente do IDEB,
anos das taxas de rendimento).

## Conteúdo: agregados e diretório de busca por nome

A base leve é um SQLite com os agregados por município e, desde a
issue #8, um diretório leve das escolas em atividade do Censo mais
recente para a busca nacional por nome, desde a issue #9 para a
comparação de escolas da família, desde a issue #10 para as
escolas que avançaram entre os dois ciclos mais recentes do IDEB,
desde a issue #11, para as escolas sem itens essenciais declarados
(a infraestrutura por escola do diretório já bastava, sem coluna
nova) e, desde a issue #15 (publicada na 0.16.0), para o
tamanho das turmas na cidade (matrículas e turmas por escola do
mesmo diretório, também sem coluna nova) e, desde a issue #12
(na main, ainda sem release), para a inclusão e educação
especial na cidade — só nos agregados por município/rede/etapa,
sem matrículas de educação especial por escola no diretório —
nenhum microdado de aluno:

| Tabela | Conteúdo |
|---|---|
| `escolas_municipio` | Escolas em atividade agregadas por ano do Censo × município × rede × recorte de etapa (`todas` ou uma etapa, contando escolas com matrículas declaradas > 0 na etapa): contagem de escolas, somas de matrículas/docentes/turmas, escolas sem o campo declarado, escolas e matrículas por etapa, infraestrutura com/sem/sem-informação por item e, desde a issue #12, os agregados pareados de inclusão (colunas `incl_*`: matrículas de educação especial total/classe comum/classe exclusiva e por etapa com denominadores pareados, escolas com alguma matrícula de educação especial, AEE por categoria e entre essas escolas, docentes de educação especial e contexto de acessibilidade entre elas) em cada recorte. |
| `ideb_municipio` | IDEB por município/rede/etapa/ano, copiado da base completa (já é agregado municipal, com a série histórica). |
| `ideb_cobertura_municipio` | Contagens de escolas com/sem IDEB divulgado por município/etapa/ano, agregadas do arquivo de escolas sem guardar nenhuma escola. |
| `rendimento_municipio` | Taxas de aprovação/reprovação/abandono por município/rede/etapa, copiadas da base completa. |
| `escolas_busca` | Diretório leve das escolas em atividade do ano de Censo mais recente: código INEP, nome e nome normalizado sem acento, município/UF, rede, localização, matrículas total e por etapa como declaradas, docentes, turmas, infraestrutura declarada por item (incluindo, desde a issue #12, sala de recursos multifuncionais, classe especial exclusiva e material pedagógico para educação especial), o IDEB mais recente divulgado por etapa e o do ciclo anterior a ele, cada um com o ano. Matrículas de educação especial por escola **não** entram no diretório: vivem só nos agregados `incl_*` de `escolas_municipio`. Escola paralisada/extinta não entra; faltante continua `NULL`, nunca zero. |

Mais `metadados` (tipo da base, formato, edições, proveniência), sem
caminho local de quem gerou. Faltante continua faltante também na base
leve: soma sem nenhum valor declarado é `NULL`, nunca zero, as
escolas sem o campo declarado são contadas à parte e escola sem IDEB
divulgado fica sem IDEB no diretório, com o motivo na resposta da
busca.

A tabela `escolas_busca` é gerada sempre, mas **opcional na
validação**: asset antigo do formato 1, publicado antes da busca por
nome, continua válido para as consultas de cidade em vez de quebrar o
download inteiro; `buscar_escola_por_nome` sobre ele recusa com
instrução (apagar o cache para baixar o asset mais recente ou gerar a
base completa), sem estimar resultado dos agregados. Asset com o
diretório, mas anterior à comparação de escolas (sem docentes,
turmas e infraestrutura por escola no diretório), também continua
válido: `comparar_escolas_da_familia` responde com o restante do
quadro e declara infraestrutura e pressão indisponíveis nessa base,
com parcialidade declarada e nada estimado do agregado;
`escolas_sem_itens_essenciais_cidade`, nesse asset (e no anterior
ao diretório), mantém denominador, por rede e por etapa a partir
do agregado `escolas_municipio` e declara a lista nominal
indisponível, sem nomear escola nenhuma a partir do agregado;
`tamanho_das_turmas_cidade`, no mesmo asset, mantém o mesmo
denominador e declara a distribuição indisponível, sem estimar
mediana, percentil ou faixa a partir do agregado. Asset com o
diretório, mas anterior às escolas que avançaram (sem o IDEB do
ciclo anterior por escola), também continua válido:
`escolas_que_avancaram_cidade` declara a parcialidade, mantém
denominador conhecido e contexto da rede, e não calcula avanço
nenhum a partir do agregado. Asset anterior aos agregados de
inclusão (sem as colunas `incl_*`) também continua válido:
`inclusao_educacao_especial_cidade` declara a parcialidade,
mantém universo, denominador e o contexto de acessibilidade que
o agregado antigo já traz e não estima número de educação
especial nenhum; `cobertura_e_metodologia` declara
`inclusao_completa_na_base_leve: false` nesse asset. O asset com
os agregados de inclusão vai anexado à próxima release pelo
mesmo processo — até lá, quem baixa o asset da release mais
recente recebe a resposta parcial declarada, nunca um número
estimado.

### O que a base leve responde — e o que exige a completa

Respondem sobre a base leve, com os mesmos números da base completa:
`escolas_da_cidade` (resumo por rede e etapa; **sem a lista nominal da
cidade**, declarado em `lista_escolas_disponivel: false` e no alerta),
`buscar_escola_por_nome` (busca nacional pelo nome, desambiguação por
cidade/UF/rede e ficha simples com rede, etapas, matrículas
declaradas, IDEB mais recente divulgado por etapa e rendimento do
município/rede rotulado como agregado),
`comparar_escolas_da_familia` (2 a 5 escolas pelo nome lado a lado,
sem ranking, com perguntas para a visita e cartão textual),
`escolas_que_avancaram_cidade` (avanço e queda de IDEB entre os
dois ciclos mais recentes, com denominador, cobertura e contexto
da rede, cartão compartilhável e roteiro do conselho escolar),
`escolas_sem_itens_essenciais_cidade` (lista citável por item
essencial declarado, com denominador e cobertura de declaração,
quem declarou não ter separado de quem não declarou, cartão
compartilhável e roteiro de cobrança para secretaria/conselho;
asset anterior à infraestrutura por escola mantém o denominador
do agregado e declara a lista nominal indisponível),
`tamanho_das_turmas_cidade` (distribuição entre escolas da média
de alunos por turma de cada escola, com mediana, percentis,
razão pareada, faixas declaradas e denominador, cartão de até
700 caracteres e roteiro para famílias e conselho; asset
anterior às turmas por escola mantém o denominador do agregado
e declara a distribuição indisponível; evolução entre anos do
Censo só na base completa com mais de um ano acumulado),
`inclusao_educacao_especial_cidade` (matrículas de educação
especial e AEE só em agregados por cidade/rede/etapa, com
denominador pareado, cobertura, acessibilidade declarada,
cartão de até 700 caracteres e roteiro para famílias e
conselho; asset anterior aos agregados `incl_*` declara a
parcialidade e não estima número de inclusão; evolução entre
anos do Censo só na base completa com mais de um ano
acumulado),
`ideb_da_cidade`,
`evolucao_ideb_cidade`, `rendimento_escolar_cidade`,
`infraestrutura_escolar`, `raio_x_educacao_cidade`,
`comparar_educacao_cidades` e `cobertura_e_metodologia`.

Exigem a base completa, com recusa declarada na base leve (nada é
estimado a partir do agregado): `ficha_da_escola` (ficha completa da
escola nomeada),
`pressao_por_vagas_cidade` e `caminho_do_aluno_cidade` (mediana,
razão pareada, concentração e continuidade são distribuições entre
escolas, que o agregado por município não guarda).

## Tamanho medido (edição de 2025)

Com o diretório de busca por nome (issue #8), gerada da base completa
real (Censo 2025, IDEB 2005–2025, taxas 2025) e conferida na busca
nacional contra a base completa (mesmas fichas simples; "sao jose"
acha 1.024 escolas em 676 cidades/UF nas duas bases):

- asset `escolas-leve.db.gz`: **24.866.453 bytes (~24,9 MB)**;
- SQLite descomprimido: 107.036.672 bytes (~107 MB);
- 180.540 escolas em atividade no diretório `escolas_busca`, além das
  linhas de agregados abaixo.

Com o diretório ampliado para a comparação de escolas da família
(issue #9, publicada na 0.12.0), gerada da mesma base completa real
e conferida na comparação de duas escolas de Vitória/ES (quadro
idêntico ao da base completa):

- asset `escolas-leve.db.gz`: **25.838.703 bytes (~25,8 MB)**;
- SQLite descomprimido: 111.030.272 bytes (~111 MB).

Com o IDEB dos dois ciclos mais recentes por escola (issue #10,
publicada na 0.13.0), gerada da mesma base completa real e
conferida nas escolas que avançaram de Vitória/ES, São Paulo/SP e
Serra/ES (seções por etapa e escolas listadas idênticas às da base
completa; asset anterior, sem as colunas novas, declara a
parcialidade):

- asset `escolas-leve.db.gz`: **26.224.969 bytes (~26,2 MB)**;
- SQLite descomprimido: 113.274.880 bytes (~113 MB).

As escolas sem itens essenciais (issue #11, publicada na
0.14.0) não ampliam o diretório: usam a infraestrutura declarada
por escola que ele já traz desde a issue #9, então o asset gerado
da mesma base completa real tem o mesmo tamanho acima e foi
conferido em Vitória/ES, Serra/ES e São Paulo/SP (itens e escolas
listadas idênticos aos da base completa). O modo demonstração
pública somente leitura (issue #13, publicado na 0.15.0) também
não amplia o diretório nem muda o formato: roda somente leitura
sobre esta mesma base leve pré-provisionada — o asset da release
é o arquivo que pré-provisiona uma futura demonstração — e
recusa iniciar sem ela ou sobre a base completa. O tamanho das
turmas na cidade (issue #15, publicado na 0.16.0)
também não amplia o diretório: usa matrículas e turmas por
escola que ele já traz desde a issue #9, então o asset gerado
da mesma base completa real tem o mesmo tamanho acima
(26.224.969 bytes) e foi conferido em Vitória/ES, Serra/ES e
São Paulo/SP (resumo, faixas, por rede e por etapa idênticos
aos da base completa). A inclusão e educação especial (issue
#12, na main, ainda sem release) amplia os agregados
`escolas_municipio` com as colunas pareadas `incl_*` e o
diretório com os três indicadores de contexto, sem matrículas
de educação especial por escola: gerada da base completa real
(Censo 2025, IDEB até 2025, taxas 2025), o asset passa a
**29.091.351 bytes (~29,1 MB)** e o SQLite descomprimido a
123.244.544 bytes (~123 MB), conferido em Vitória/ES (180
escolas em atividade, 178 declararam matrículas de educação
especial: 5.307 matrículas, 6,8% das 77.662 pareadas, classe
comum 99,7% do pareado, 166 escolas com alguma matrícula de
educação especial, AEE oferecido em 102 e não oferecido em 64
delas), Serra/ES (231 escolas, 230 declararam: 8.317
matrículas, 6,8% das 122.802 pareadas, classe comum 99,9%,
225 com alguma, AEE em 111 e não oferecido em 114) e São
Paulo/SP (7.310 escolas, 7.187 declararam: 76.673 matrículas,
3,1% das 2.512.355 pareadas, classe comum 96,7%, 5.422 com
alguma, AEE em 1.133 e não oferecido em 4.289) — resumo, por
rede, por etapa e cartão idênticos aos da base completa nas
três cidades. Esse asset novo só chega a quem instala quando
anexado à próxima release; até lá, o asset da release mais
recente responde a inclusão com a parcialidade declarada. No
asset antigo sem
diretório, da 0.10.0, o denominador dos itens essenciais de
Vitória/ES a partir do agregado conferiu com o da base completa,
com a lista nominal declarada indisponível.

Sem o diretório, como publicada na 0.10.0:

- asset `escolas-leve.db.gz`: **16.554.015 bytes (~16,5 MB)** — contra
  ~840 MB de download do pipeline completo;
- SQLite descomprimido: 75.972.608 bytes (~76 MB), contra 347 MB da
  base completa;
- 68.134 linhas de agregados de escolas, 376.990 de IDEB municipal,
  150.366 de cobertura do IDEB e 76.605 de taxas de rendimento;
  5.571 municípios com escola em atividade;
- SHA-256 do asset medido:
  `edb3fd41e621b001fe06caf1e8fd12c498c31178326185b7d2dc932c29bf2b4d`
  (o manifesto de cada release declara o seu; o cliente confere contra
  o manifesto baixado, não contra este documento).

Conferência feita na geração: para Vitória/ES, São Paulo/SP, Serra/ES
e Manaus/AM, resumo de escolas, séries e cobertura do IDEB, evolução,
taxas de rendimento e infraestrutura da base leve são idênticos aos da
base completa; raio-x e comparação respondem declarando
`fonte.base.tipo = "leve"`.

## Download, integridade e cache

- URLs padrão (release mais recente):
  `https://github.com/gersonfreire/escola-da-minha-cidade-mcp/releases/latest/download/escolas-leve.json`
  e `.../escolas-leve.db.gz`. Só `https` é aceito (ou `file`, para
  espelho local configurado pelo próprio usuário).
- O manifesto declara formato, SHA-256, tamanho do asset, edições e
  contagens (incluindo `escolas_busca`). O cliente recusa manifesto
  sem SHA-256 válido, asset com tamanho ou soma divergente, gzip
  corrompido, SQLite inválido, base com tabela da base completa e
  formato não suportado — sempre com erro claro e a instrução manual.
- Tetos de segurança: manifesto ≤ 1 MB, asset ≤ 64 MB, SQLite
  descomprimido ≤ 256 MB.
- O cache só aparece depois de baixar, conferir, descomprimir e
  validar (publicação atômica). Cache inválido é ignorado e baixado de
  novo na próxima consulta.
- `cobertura_e_metodologia` nunca baixa nada: sem base, só declara o
  estado e que a primeira consulta baixa a base leve.
- Para pré-baixar (por exemplo, numa imagem ou volume):
  `escola-da-minha-cidade-base-leve baixar`.

### Variáveis de ambiente

| Variável | Efeito |
|---|---|
| `ESCOLA_DA_MINHA_CIDADE_BASE_LEVE=0` | Desliga o download automático (volta o comportamento antigo: erro com instrução de gerar a base). |
| `ESCOLA_DA_MINHA_CIDADE_BASE_LEVE_CACHE` | Caminho do cache da base leve (padrão `dados/escolas-leve.db`). |
| `ESCOLA_DA_MINHA_CIDADE_BASE_LEVE_URL` | URL do asset (espelho próprio). |
| `ESCOLA_DA_MINHA_CIDADE_BASE_LEVE_MANIFESTO_URL` | URL do manifesto (espelho próprio). |

## Geração reproduzível e processo de release

A base leve é gerada **da base completa** já validada pelo pipeline,
nunca direto dos arquivos brutos:

```bash
escola-da-minha-cidade-atualizar            # base completa em dados/escolas.db
escola-da-minha-cidade-base-leve gerar \
    --base dados/escolas.db \
    --saida dist/escolas-leve.db.gz         # + dist/escolas-leve.json ao lado
```

Mesma base de origem gera o mesmo asset (inserções ordenadas, gzip com
`mtime` fixo): o SHA-256 do manifesto é reproduzível e conferível.

No processo de release, o workflow **Base leve da release**
(`.github/workflows/base-leve.yml`, disparo manual com a tag) roda os
testes, gera a base completa dos arquivos oficiais do INEP, gera a
base leve e anexa `escolas-leve.db.gz` + `escolas-leve.json` à release
indicada. Enquanto esse arquivo de workflow não estiver no
repositório, o passo equivalente é manual: gerar os dois arquivos
como acima e anexá-los à release (por exemplo,
`gh release upload <tag> dist/escolas-leve.db.gz dist/escolas-leve.json`). Como o cliente baixa da release mais recente, **toda release
nova precisa receber os dois assets** (rodando o workflow para a tag
dela), senão a primeira consulta de quem instalar aquela versão falha
com erro claro e o caminho manual — sem número inventado, mas com o
atrito de volta. Anexar os assets é passo do processo de release, ao
lado da publicação no PyPI e no registro MCP.

## Licença e atribuição

Os dados são os dados abertos do INEP (Censo Escolar, IDEB e Taxas de
Rendimento Escolar), sob CC BY 4.0 (Portaria INEP nº 496/2021) — ver
[validacao-real-inep.md](validacao-real-inep.md). A base leve redistribui
agregados e o diretório leve de busca derivados, com a fonte e a
edição declaradas no manifesto,
nos metadados e em toda resposta (`fonte`). Microdados de aluno nunca
são baixados, lidos ou redistribuídos; a base bruta e a base completa
continuam fora do repositório.
