# Validação da fonte INEP — spike (25/12/2026)

Relatório do spike do projeto `escola-da-minha-cidade-mcp`, medido sobre os
arquivos oficiais mais recentes baixados em 25/12/2026: Censo Escolar 2025 e
IDEB 2025 (resultados divulgados em 2026). ENEM foi avaliado sem baixar
microdados de participante, pela regra do projeto: só agregados por
escola/município, microdados de aluno nunca.

## Resumo executivo

- **Censo Escolar 2025 sustenta o MVP**: 214.192 escolas, 5.571 municípios,
  tabelas agregadas por escola (matrículas, docentes, turmas, gestores),
  código INEP da escola (`CO_ENTIDADE`) e código IBGE do município
  (`CO_MUNICIPIO`) presentes e íntegros.
- **IDEB 2025 sustenta o MVP**: arquivos por escola e por município nas três
  etapas, com série histórica completa no mesmo arquivo (anos iniciais e
  finais desde 2005; ensino médio desde 2017), chave por escola/município+rede
  sem duplicados.
- **ENEM agregado por escola/cidade não existe como fonte oficial atual**: o
  INEP não calcula nem divulga ENEM por escola desde a edição de 2015. A
  ferramenta `enem_da_cidade` do desenho **não pode entrar no MVP** sem violar
  a regra de não ingerir microdados de participante. Recomendação: tirar do
  MVP, registrar a limitação e revisitar se houver divulgação oficial
  agregada futura.
- **Sem endereço, bairro ou CEP no Censo 2025**: a tabela de escola não traz
  esses campos. Filtro por bairro/trecho de endereço e "perto de mim" são
  inviáveis com esta fonte; distrito/subdistrito existem, mas sem garantia de
  preenchimento útil (não medido neste spike).
- **Tamanhos**: download do Censo 537 MB (ZIP sem compressão dos CSVs);
  IDEB, 269 MB somando os seis arquivos (cada um traz .xlsx e .ods
  duplicados). Base SQLite enxuta só com as colunas do MVP do Censo:
  37,6 MB medidos em protótipo.

## Censo Escolar 2025

Arquivo: `microdados_censo_escolar_2025_.zip` (atenção ao sublinhado extra
antes da extensão), de
`https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_2025_.zip`.
Tamanho: 537.217.189 bytes. MD5 medido: `441bebb63fa9573fe7594e7d5c01ee79`.
Conteúdo interno em `microdados_censo_escolar_2025_v2/`, com dicionário de
dados em planilha, questionários em PDF e seis tabelas CSV separadas — a
edição de 2025 abandonou o arquivo único das edições anteriores.

Os CSVs vêm **armazenados sem compressão dentro do ZIP** (tamanho comprimido
igual ao original), delimitador `;`, codificação latin-1. Isso explica o
download grande e pede ingestão em fluxo, sem carregar tabela inteira em
memória.

| Tabela | Linhas | Colunas | Tamanho CSV |
|---|---|---|---|
| Escola | 214.192 | 290 | 141 MB |
| Matrícula | 178.766 | 263 | 123 MB |
| Turma | 178.772 | 218 | 100 MB |
| Docente | 178.772 | 184 | 88 MB |
| Gestor Escolar | 180.540 | 88 | 52 MB |
| Curso Técnico | 32.136 | 49 | 8 MB |

Todas as tabelas são agregadas por escola: contagens `QT_*` por etapa,
sexo, raça/cor, faixa etária etc. Não há linha por aluno, docente ou turma
individual. As tabelas de matrícula/docente/turma cobrem 178.766–178.772
escolas; gestor, 180.540; todas as chaves `CO_ENTIDADE` existem na tabela
Escola (zero órfãs medidas).

### Cobertura e qualidade medidas

- Escolas: 214.192 linhas, `CO_ENTIDADE` sem duplicados, 5.571 municípios
  (todos), 27 UFs.
- Situação de funcionamento: 180.540 em atividade, 29.780 paralisadas,
  3.872 extintas no ano do Censo. Escolas em atividade cobrem os 5.571
  municípios. **O MVP deve filtrar por situação** e declarar o filtro;
  listar escola extinta como se existisse seria erro grave.
- Dependência administrativa: municipal 128.145, privada 51.758, estadual
  33.561, federal 728. Localização: urbana 144.217, rural 69.975.
- Etapas ofertadas (escolas com a etapa): anos iniciais 99.682, pré-escola
  98.010, creche 78.186, anos finais 61.016, ensino médio 26.822, EJA
  fundamental 23.299, EJA médio 8.746.
- Matrículas somadas: 46.018.380 na educação básica; creche 4.182.646,
  pré-escola 5.103.536, anos iniciais 14.514.244, anos finais 11.292.523,
  ensino médio 7.370.879. Docentes: 2.992.045. Turmas: 2.233.976.
- Infraestrutura (sobre as 214.192 linhas; os 33.652 vazios correspondem às
  escolas paralisadas/extintas): internet 170.762, banda larga 149.966,
  água potável 174.355, biblioteca 66.522, quadra de esportes 72.800,
  laboratório de informática 52.102, laboratório de ciências 25.637,
  banheiro acessível (PNE) 102.991, sem nenhum item de acessibilidade
  38.790. Percentuais do produto devem usar denominador de escolas em
  atividade com campo preenchido, declarado.
- CNPJ: `NU_CNPJ_ESCOLA_PRIVADA` e `NU_CNPJ_MANTENEDORA` vazios em 171.738
  linhas — exatamente o universo público mais parte das privadas sem
  preenchimento. CNPJ serve como campo estável só para parte das privadas;
  **não é chave de cruzamento geral** com os projetos irmãos. A chave comum
  continua sendo o código IBGE do município.
- Nome da escola, município e código IBGE: zero vazios medidos.
- Endereço, bairro e CEP: **campos inexistentes** na tabela Escola 2025.

### O que dá para responder por cidade (Censo)

Escolas da cidade por rede/etapa/localização, matrículas por etapa,
docentes, turmas e média de alunos por turma (derivada, com denominador
declarado), infraestrutura com percentual e denominador, oferta de
creche/pré-escola em valores absolutos, ficha da escola pelo código INEP
ou nome+cidade. Não dá: endereço/bairro/proximidade, vagas ociosas (o
Censo mede matrícula, não capacidade), frequência ou desempenho do aluno.

## IDEB 2025

Seis arquivos em `https://download.inep.gov.br/ideb/resultados/`, padrão
`divulgacao_<etapa>_<escolas|municipios>_2025.zip`, cada um com a mesma
planilha em `.xlsx` e `.ods` e um arquivo de MD5. Somados: 268.761.964
bytes. A ingestão deve baixar o ZIP e ler só o `.xlsx`.

Formato largo: 9 linhas de título, cabeçalho técnico na linha 10
(`SG_UF`, `CO_MUNICIPIO`, `NO_MUNICIPIO`, `ID_ESCOLA`/`REDE`, depois blocos
por edição: aprovação por série, indicador de rendimento, notas SAEB,
`VL_OBSERVADO_<ano>`, projeções até 2021). Linhas de rodapé após os dados
exigem filtrar por UF válida. Valor ausente vem como `-`, não como vazio.
Chaves sem duplicados nos seis arquivos.

| Arquivo | Linhas válidas | Municípios | IDEB 2025 preenchido |
|---|---|---|---|
| Anos iniciais — escolas | 66.138 | 5.570 | 42.454 (64,2%) |
| Anos finais — escolas | 48.005 | 5.571 | 33.448 (69,7%) |
| Ensino médio — escolas | 22.171 | 5.563 | 17.584 (79,3%) |
| Anos iniciais — municípios | 14.517 | 5.569 | 11.907 (82,0%) |
| Anos finais — municípios | 14.413 | 5.569 | 12.419 (86,2%) |
| Ensino médio — municípios | 11.752 | 5.563 | 11.127 (94,7%) |

- Redes nos arquivos de município: Pública, Municipal, Estadual e Federal
  (esta última rara: 16–522 linhas). Nos de escola, anos iniciais/finais
  trazem só redes públicas; ensino médio inclui privada (1.247 escolas).
- Série histórica no mesmo arquivo: anos iniciais/finais de 2005 a 2025
  (11 edições), ensino médio de 2017 a 2025 (5 edições). Evolução da rede
  sai de um único download, sem baixar edições antigas.
- Faltante não é zero: escola sem IDEB 2025 pode não ter participado, não
  ter atingido participação mínima ou não ofertar a etapa. A resposta deve
  dizer "sem IDEB divulgado em 2025", nunca imputar valor.
- Valores observados medidos entre 0,8 e 10,0. O teto 10,0 aparece em
  município de anos iniciais e escola de anos iniciais — plausível em
  rede pequena, mas o produto não deve destacar extremos sem contexto de
  tamanho da rede.

### O que dá para responder por cidade (IDEB)

IDEB da rede municipal/estadual/pública por etapa com série histórica,
IDEB da escola quando divulgado, componentes (aprovação, rendimento,
notas SAEB) separados, comparação entre cidades com ano e rede declarados.
Não dá: IDEB de creche/pré-escola (não existe), IDEB de escola privada nos
anos iniciais/finais (não divulgado), meta/projeção atual (projeções param
em 2021 nos arquivos medidos).

## ENEM

Não há arquivo oficial agregado por escola ou município para baixar. O INEP
deixou de calcular e divulgar o ENEM por escola a partir da edição de 2015;
as edições de 2005 a 2015 seguem disponíveis, mas defasadas demais para o
produto. Os microdados atuais são por participante — fora do desenho por
regra do projeto, e por isso **não foram baixados neste spike**.

Consequência para o desenho:

- `enem_da_cidade` sai do MVP e do roadmap próximo; a limitação entra nos
  READMEs desde o dia um, com a explicação de que média por escola
  calculada por terceiros a partir de microdados não é divulgação oficial.
- Se um dia houver divulgação oficial agregada (por escola, rede ou
  município), a ferramenta volta como item de roadmap com validação
  própria. Nada é prometido antes disso.

## Riscos e decisões para o pipeline

1. **Download pesado e servidor instável**: 537 MB do Censo a cerca de
   670 kB/s medidos (aprox. 13 minutos) e recusas intermitentes de conexão
   nos arquivos do IDEB, resolvidas com nova tentativa. O comando de
   atualização precisa de retomada (`Range`), nova tentativa com espera e
   conferência de tamanho/MD5 antes de abrir o ZIP.
2. **Layout muda entre edições**: 2025 separou as tabelas e o nome do
   arquivo ganhou sublinhado extra; o IDEB mantém formato largo com
   cabeçalho na linha 10. Validação de schema por arquivo abortando a
   carga inteira, como desenhado, é obrigatória — nunca carregar pela
   metade.
3. **Codificação latin-1 e delimitador `;`** no Censo; planilha com título
   e `-` como ausente no IDEB. Normalizar na ingestão, nunca na consulta.
4. **Filtro de situação de funcionamento** no Censo e denominadores
   explícitos em infraestrutura e IDEB.
5. **Base local enxuta**: protótipo SQLite só com colunas do MVP do Censo
   mediu 37,6 MB. Com IDEB em formato longo e anos acumulados, a ordem de
   grandeza segue dezenas de MB, não centenas — viável para base local sem
   embutir no pacote.
6. **Licença de redistribuição** da base derivada continua a confirmar
   antes de qualquer publicação de dataset; base bruta fora do repositório,
   como nos irmãos.

## Veredito

Spike aprovado com um corte: **Censo Escolar + IDEB sustentam o MVP**
(escolas da cidade, ficha da escola, IDEB da cidade, infraestrutura,
cobertura e metodologia). **ENEM sai do MVP** por falta de fonte agregada
oficial. Próximo item do roadmap: pipeline de ingestão com retomada,
validação de schema e publicação atômica da base local.
