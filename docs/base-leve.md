# Base leve pré-agregada — primeira consulta sem baixar o INEP (issue #7)

## Problema

Antes da primeira resposta, era preciso rodar o pipeline completo e
baixar os arquivos pesados do INEP (Censo Escolar, IDEB e taxas de
rendimento somam cerca de 840 MB na edição de 2025). Para o público do
projeto — pai ou mãe pesquisando a escola da cidade — esse atrito mata
a primeira consulta.

## Desenho

Uma **base leve pré-agregada por município** é publicada como asset da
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

## Conteúdo: só agregados

A base leve é um SQLite com quatro tabelas de dados, nenhuma com linha
de escola, código INEP de escola ou microdado:

| Tabela | Conteúdo |
|---|---|
| `escolas_municipio` | Escolas em atividade agregadas por ano do Censo × município × rede × recorte de etapa (`todas` ou uma etapa, contando escolas com matrículas declaradas > 0 na etapa): contagem de escolas, somas de matrículas/docentes/turmas, escolas sem o campo declarado, escolas e matrículas por etapa e, no recorte `todas`, infraestrutura com/sem/sem-informação por item. |
| `ideb_municipio` | IDEB por município/rede/etapa/ano, copiado da base completa (já é agregado municipal, com a série histórica). |
| `ideb_cobertura_municipio` | Contagens de escolas com/sem IDEB divulgado por município/etapa/ano, agregadas do arquivo de escolas sem guardar nenhuma escola. |
| `rendimento_municipio` | Taxas de aprovação/reprovação/abandono por município/rede/etapa, copiadas da base completa. |

Mais `metadados` (tipo da base, formato, edições, proveniência), sem
caminho local de quem gerou. Faltante continua faltante também na base
leve: soma sem nenhum valor declarado é `NULL`, nunca zero, e as
escolas sem o campo declarado são contadas à parte.

### O que a base leve responde — e o que exige a completa

Respondem sobre a base leve, com os mesmos números da base completa:
`escolas_da_cidade` (resumo por rede e etapa; **sem a lista nominal**,
declarado em `lista_escolas_disponivel: false` e no alerta),
`ideb_da_cidade`, `evolucao_ideb_cidade`, `rendimento_escolar_cidade`,
`infraestrutura_escolar`, `raio_x_educacao_cidade`,
`comparar_educacao_cidades` e `cobertura_e_metodologia`.

Exigem a base completa, com recusa declarada na base leve (nada é
estimado a partir do agregado): `ficha_da_escola` (escola nomeada),
`pressao_por_vagas_cidade` e `caminho_do_aluno_cidade` (mediana,
razão pareada, concentração e continuidade são distribuições entre
escolas, que o agregado por município não guarda).

## Tamanho medido (edição de 2025)

Gerada da base completa real (Censo 2025, IDEB 2005–2025, taxas 2025):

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
  contagens. O cliente recusa manifesto sem SHA-256 válido, asset com
  tamanho ou soma divergente, gzip corrompido, SQLite inválido, base
  com tabela por escola e formato não suportado — sempre com erro
  claro e a instrução manual.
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
só agregados derivados, com a fonte e a edição declaradas no manifesto,
nos metadados e em toda resposta (`fonte`). Microdados de aluno nunca
são baixados, lidos ou redistribuídos; a base bruta e a base completa
continuam fora do repositório.
