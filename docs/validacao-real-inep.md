# Validação real — download do INEP, GHCR e licença (issue #3)

Conferência feita em 28/12/2026 contra os arquivos reais da edição de
2025, baixados pelo próprio pipeline (`baixar_com_retomada`, com
retomada por `Range` e conferência de tamanho), mais a visibilidade
pública da imagem no GHCR e a licença de redistribuição dos dados.
Complementa o spike de [validacao-fonte-inep.md](validacao-fonte-inep.md)
(medições da fonte) e
[validacao-taxas-rendimento.md](validacao-taxas-rendimento.md) (taxas
de rendimento): aqui o que se confere é a **ingestão** — o código que
roda na máquina de quem usa — contra esses arquivos.

## Arquivos baixados e lidos

| Arquivo | Bytes | MD5 do ZIP |
|---|---:|---|
| `tx_rend_municipios_2025.zip` | 32.853.597 | `daf5cf01af5ee4cf41b24c779e02106f` |
| `divulgacao_anos_iniciais_municipios_2025.zip` | 25.308.289 | `dc443197b6d6f777eb611486ceedc743` |
| `divulgacao_anos_finais_municipios_2025.zip` | 24.381.009 | `dc508c3948ed0392fb1a08e2cf46ee49` |
| `divulgacao_ensino_medio_municipios_2025.zip` | 8.531.020 | `0c1dcb04b5ff57bc1f386cadf31c5319` |
| `divulgacao_anos_iniciais_escolas_2025.zip` | 112.185.922 | `180558b2b20786b830dd82ca6aa0f4eb` |
| `divulgacao_anos_finais_escolas_2025.zip` | 80.112.586 | `004dbf58ed5e531b6f7923dc8572eff0` |
| `divulgacao_ensino_medio_escolas_2025.zip` | 18.989.748 | `ac415d33b70291bc0efb67d108e8f066` |
| `microdados_censo_escolar_2025_.zip` | 537.217.189 | `441bebb63fa9573fe7594e7d5c01ee79` |

O servidor do INEP derruba conexões de forma intermitente (medido de
novo nesta rodada, inclusive em requisições parciais); a retomada com
`Range` e a nova tentativa com espera são o que faz o download
completar sem intervenção.

## Taxas de rendimento

Detalhe completo em
[validacao-taxas-rendimento.md](validacao-taxas-rendimento.md).
Resumo da ingestão: 65.670 linhas lidas, 76.605 registros gravados
(25.535 recortes de localização total × 3 etapas), 5.571 municípios,
descartes de 40.134 linhas de localização não total e 1 de rodapé,
15.621 faltantes (`--`) em cada taxa, nenhum percentual fora de
0–100, soma das três taxas em 100% do denominador onde existem. O
download automático de ponta a ponta (sem arquivo informado, voltando
da edição inexistente de 2026 para a de 2025) gerou a base e a
ferramenta respondeu sobre ela.

## IDEB: linhas, descartes e componentes

Lidos com `ler_ideb`, o mesmo código da carga:

| Arquivo | Linhas lidas | Chaves | Registros (formato longo) | Descartes |
|---|---:|---:|---:|---|
| Anos iniciais — municípios | 14.537 | 14.517 | 159.687 | 20 sem UF válida (rodapé) |
| Anos finais — municípios | 14.429 | 14.413 | 158.543 | 16 sem UF válida (rodapé) |
| Ensino médio — municípios | 11.766 | 11.752 | 58.760 | 14 sem UF válida (rodapé) |
| Anos iniciais — escolas | 66.154 | 66.138 | 727.518 | 16 sem UF válida (rodapé) |
| Anos finais — escolas | 48.021 | 48.005 | 528.055 | 16 sem UF válida (rodapé) |
| Ensino médio — escolas | 22.185 | 22.171 | 110.855 | 14 sem UF válida (rodapé) |

Os números batem com os medidos no spike (chaves e IDEB 2025
preenchido: 11.907 / 12.419 / 11.127 nos municípios e 42.454 /
33.448 / 17.584 nas escolas, nas três etapas). Os seis arquivos do
IDEB foram baixados e lidos nesta conferência.

**Nomes de colunas dos componentes, confirmados no arquivo real**
(cabeçalho técnico na linha 10, formato largo):

- IDEB observado: `VL_OBSERVADO_<ano>`
- Indicador de rendimento: `VL_INDICADOR_REND_<ano>`
- Nota média do SAEB: `VL_NOTA_MEDIA_<ano>` (ao lado de
  `VL_NOTA_MATEMATICA_<ano>` e `VL_NOTA_PORTUGUES_<ano>`, que o
  pipeline não lê)
- Aprovação por série: `VL_APROVACAO_<ano>_SI_4`, `_SI`, `_1`…`_4`
  (não lidas; as taxas separadas vêm do arquivo de rendimento)
- Projeções: `VL_PROJECAO_<ano>` até 2021 (não lidas)

Nos seis arquivos, todo registro de 2025 com IDEB divulgado também
traz indicador de rendimento e nota média preenchidos — os
componentes não ficam nulos por nome de coluna errado. Série
histórica no mesmo arquivo: anos iniciais/finais de 2005 a 2025 (11
edições), ensino médio de 2017 a 2025 (5 edições).

## Censo Escolar

## Censo Escolar

Baixado pelo pipeline (537.217.189 bytes em cerca de 12 minutos, MD5
`441bebb63fa9573fe7594e7d5c01ee79`, o mesmo medido no spike) e lido
com `ler_censo`, o mesmo código da carga:

- Tabela de escola identificada de forma única
  (`Tabela_Escola_2025_V2.csv`); todas as colunas do MVP encontradas
  nas tabelas agregadas — matrículas na Tabela_Matricula, docentes na
  Tabela_Docente, turmas na Tabela_Turma e infraestrutura na própria
  Tabela_Escola. Nenhuma coluna obrigatória ausente.
- 214.192 linhas lidas e **214.192 escolas gravadas, zero descartes**
  (sem código duplicado, sem município inválido, sem situação
  desconhecida e sem linha complementar órfã ou duplicada).
- Situação: 180.540 em atividade, 29.780 paralisadas, 3.872 extintas
  no ano; 5.571 municípios — os mesmos números do spike.
- Matrículas da educação básica somadas: 46.018.380, também como no
  spike. Escola sem linha nas tabelas complementares (paralisada/
  extinta, em geral) fica com contagem faltante (`None`), nunca zero:
  35.426 escolas sem `QT_MAT_BAS` na fonte.


## Base completa gerada dos arquivos reais

Com os oito arquivos reais em disco (Censo, seis do IDEB e taxas), o
pipeline publicou a base completa em cerca de 2,5 minutos de leitura e
gravação: 214.192 escolas, 376.990 registros de IDEB por município,
1.366.428 de IDEB por escola e 76.605 de taxas de rendimento; base
SQLite de 363.036.672 bytes, anos de Censo [2025], IDEB
[2005…2025] e rendimento [2025]. O `raio_x_educacao_cidade` de
Vitória/ES respondeu sobre essa base sem falha parcial (180 escolas
em atividade, seção de rendimento com 18 recortes de rede × etapa) e
`cobertura_e_metodologia` declarou os mesmos registros. A base gerada
nesta conferência ficou fora do repositório, como manda o desenho.

## Imagem pública no GHCR

Conferida em 28/12/2026 **sem autenticação**: token anônimo de
leitura do GHCR para `gersonfreire/escola-da-minha-cidade-mcp` e
manifestos das tags `latest` e `0.7.0` respondendo HTTP 200 (índice
OCI multi-arquitetura). Ou seja, a imagem está pública e baixável por
qualquer pessoa, como os READMEs anunciam. O contêiner em si não foi
executado nesta conferência — a prova é a visibilidade e o manifesto,
não uma subida do servidor a partir da imagem.

## Licença de redistribuição

Os dados abertos do INEP estão sob **Creative Commons Atribuição 4.0
Internacional (CC BY 4.0)**, instituída como licença padrão dos dados
abertos do instituto pela **Portaria INEP nº 496, de 13 de outubro de
2021** (art. 1º), cujo art. 3º permite a reprodução total ou parcial
dos dados produzidos pelo INEP desde que citada a fonte.

O que isso significa para este projeto:

- Redistribuir uma base derivada seria permitido com atribuição —
  mas o projeto **não publica base derivada**: a imagem Docker não
  embute base, o repositório não carrega dado bruto e cada instalação
  gera a base local baixando os arquivos oficiais.
- A atribuição já viaja em toda resposta (bloco `fonte` com a fonte
  oficial e o ano do dado) e na exportação Markdown/CSV.
- Isto é leitura da portaria publicada, não parecer jurídico; o
  rodapé institucional do site do INEP cita outra licença para o
  conteúdo do site, que não é a dos conjuntos de dados abertos.

## Reproduzir

Os testes contra a fonte real ficam fora da rodada normal e baixam os
arquivos de verdade:

```bash
pytest -m fonte_real
```

(taxas de rendimento de 2025 e IDEB por município de anos iniciais,
~58 MB somados; conferem schema, cobertura, componentes e a regra de
faltante nunca virar zero.)
