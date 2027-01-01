<!-- mcp-name: io.github.gersonfreire/escola-da-minha-cidade-mcp -->

[![PyPI](https://img.shields.io/pypi/v/escola-da-minha-cidade-mcp)](https://pypi.org/project/escola-da-minha-cidade-mcp/) [![Downloads](https://img.shields.io/pypi/dm/escola-da-minha-cidade-mcp)](https://pypi.org/project/escola-da-minha-cidade-mcp/) [![Estrelas no GitHub](https://img.shields.io/github/stars/gersonfreire/escola-da-minha-cidade-mcp)](https://github.com/gersonfreire/escola-da-minha-cidade-mcp) [![Licença MIT](https://img.shields.io/github/license/gersonfreire/escola-da-minha-cidade-mcp)](LICENSE)

# Escola da Minha Cidade — escolas e IDEB (dados abertos do INEP)

[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/gersonfreire/escola-da-minha-cidade-mcp/badge)](https://securityscorecards.dev/viewer/?uri=github.com/gersonfreire/escola-da-minha-cidade-mcp)

Pergunte ao seu assistente como estão as escolas da sua cidade — com fonte,
ano do dado e contexto, sem ranking injusto.

Servidor MCP (Model Context Protocol) sobre os dados abertos do INEP: Censo
Escolar e IDEB por escola, rede e município. Projeto independente e não
oficial, sem vínculo com o INEP.

> **Na main, ainda sem release** — inclusão e educação especial
> na cidade (`inclusao_educacao_especial_cidade`, #12) e painel
> visual da cidade como MCP App com fallback textual completo
> (#14): matrículas de educação especial e atendimento
> educacional especializado (AEE) só em agregados por
> cidade/rede/etapa, com denominador pareado, cobertura,
> acessibilidade declarada, cartão de até 700 caracteres e
> roteiro para famílias e conselho — sem identificar aluno ou
> escola, sem diagnóstico, lista de escolas "inclusivas" nem
> recomendação de matrícula. O painel lê o raio-x, os itens
> essenciais e a inclusão sem calcular número novo, com fonte,
> denominador e limites visíveis; cliente sem MCP Apps recebe a
> mesma resposta em texto. No código da main são dezessete
> ferramentas e oito roteiros; a versão publicada continua a
> 0.16.0 abaixo, com dezesseis e sete, até a próxima release
> semanal, que precisa anexar o asset leve novo com os
> agregados de inclusão.
>
> **Versão 0.16.0 (01/01/2027)** — publicação no GitHub, no
> PyPI (`escola-da-minha-cidade-mcp`) e no registro oficial de
> servidores MCP, com a ferramenta `tamanho_das_turmas_cidade`
> (#15): distribuição entre escolas da média de alunos por turma
> de cada escola (mediana, percentis, razão pareada e faixas
> declaradas), por rede e etapa, sempre com denominador, cartão
> compartilhável de até 700 caracteres e roteiro de perguntas
> para famílias e conselho escolar, sem ranking nem recomendação
> de matrícula; a unidade é a escola, não a turma de cada aluno,
> e turmas são totais da escola, não por etapa nem por turno.
> Responde na base leve e na completa com os mesmos números, sem
> coluna nova; asset leve anterior declara a parcialidade e
> mantém o denominador do agregado. Dezesseis ferramentas no
> total e sete roteiros prontos, ao lado do modo demonstração
> pública somente leitura (#13), publicado na 0.15.0:
> código pronto e testado, **nenhum endpoint
> hospedado e nenhum custo contratado** — hospedar exige decisão
> nova, com provedor, valor e teto mensal aprovados antes (teto
> autorizado nesta etapa: R$ 0/mês). Com `MCP_DEMONSTRACAO=1` no
> transporte HTTP, o endpoint fica sem chave, conta ou cadastro
> (incompatível com token, caminho secreto e OAuth), somente
> leitura sobre a base leve pré-provisionada — recusa iniciar sem
> ela ou sobre a base completa, e nenhuma chamada de visitante
> baixa base nem escreve em disco —, com limite de 30
> requisições/minuto por origem e teto de 50.000 requisições/mês
> no próprio processo (`429` com `Retry-After`; configuráveis,
> nunca ilimitados), corpo de até 256 KiB, no máximo 100 sessões,
> `/health` aberto fora dos tetos declarando o modo e campo
> `demonstracao` em toda resposta, com os limites e o caminho
> para a instalação local completa, sem disponibilidade
> garantida e sem pedido de estrela; decisão registrada em
> [docs/demonstracao.md](docs/demonstracao.md). O modo
> local/stdio continua gratuito, completo e sem tetos, com as
> dezesseis ferramentas e os sete roteiros prontos, ao lado da
> ferramenta `escolas_sem_itens_essenciais_cidade` (#11): lista
> citável das
> escolas em atividade sem itens essenciais declarados no Censo
> (biblioteca, laboratórios, quadra, internet, banda larga, água
> potável, banheiro acessível e acessibilidade), por rede e etapa,
> sempre com denominador — universo, declararam, sem o item e
> cobertura de declaração —, quem declarou não ter separado de
> quem não declarou (ausência de declaração nunca vira "não tem"),
> sem ranking nem recomendação de matrícula, com cartão
> compartilhável e roteiro de cobrança para secretaria/conselho
> (fato da fonte, lacuna da fonte e documento a pedir). Responde
> na base leve com a infraestrutura por escola do diretório e na
> completa com os mesmos números, sem coluna nova na base leve;
> asset leve anterior declara a parcialidade e mantém o
> denominador do agregado, sem nomear escola — dezesseis ferramentas
> no total e sete roteiros prontos, ao lado das escolas que mais
> avançaram `escolas_que_avancaram_cidade` (#10: maior avanço de
> IDEB entre os dois ciclos mais recentes com divulgação, por
> etapa e rede, e as com queda, ordenadas só pela variação, sem
> ranking de qualidade nem recomendação de matrícula, com ano dos
> ciclos, cobertura e denominador explícitos e roteiro de
> perguntas para o conselho escolar; o diretório leve
> `escolas_busca` é ampliado com o IDEB dos dois ciclos mais
> recentes por escola, asset anterior declara a parcialidade e
> não calcula avanço nenhum a partir do agregado), da
> comparação de escolas para a família
> `comparar_escolas_da_familia` (#9: 2 a 5 escolas pelo nome, com
> cidade/UF na entrada ou código INEP para desambiguar, quadro
> lado a lado na ordem informada, sem ranking nem recomendação de
> matrícula, perguntas práticas para a visita e cartão textual
> compartilhável), da busca nacional pelo nome da escola
> `buscar_escola_por_nome` (#8) e das ferramentas
> `pressao_por_vagas_cidade`
> (onde a rede está mais pressionada, por rede e etapa, sem
> promessa de vaga) e `caminho_do_aluno_cidade` (onde a trajetória
> aperta ao trocar de etapa ou de rede, com comparação a cidades
> do mesmo porte), o OAuth 2.1 como
> *resource server* no modo HTTP
> (sem cobrança: o modo local/stdio continua gratuito e completo,
> com as dezesseis ferramentas), o download automático das taxas de
> rendimento ligado e conferido contra o arquivo real da edição de
> 2025, a validação real do Censo Escolar e do IDEB registrada, a
> ferramenta `rendimento_escolar_cidade` (aprovação, reprovação e
> abandono por rede e etapa, com seção no raio-x), o apoio pelo
> Patreon ativado, o modo HTTP protegido opcional, a seção de
> instalação e clientes testados e a imagem Docker no GHCR
> (`ghcr.io/gersonfreire/escola-da-minha-cidade-mcp`).
> O spike de validação da fonte está concluído
> ([docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md)) e o
> pipeline de ingestão com as ferramentas do MVP, o raio-x da
> educação da cidade, a comparação entre cidades e a evolução do
> IDEB entre ciclos funciona sobre a base local. Instalação:
> `uvx escola-da-minha-cidade-mcp` (transporte stdio); sem base local,
> a primeira consulta baixa a base leve pré-agregada (seção abaixo) e
> a base completa continua disponível com
> `escola-da-minha-cidade-atualizar`.
> Veja o [ROADMAP.md](ROADMAP.md).

Se este projeto for útil para você, **dê uma estrela no repositório**:
https://github.com/gersonfreire/escola-da-minha-cidade-mcp — é o sinal mais
simples de que vale continuar.

## Apoie a manutenção pelo Patreon

Quem quiser apoiar a manutenção com um valor mensal pode fazê-lo pelo
Patreon: <https://www.patreon.com/gersonamorim>. O apoio é voluntário e
nenhuma funcionalidade depende dele: o servidor continua gratuito e
completo para quem não apoiar, e a estrela acima segue sendo a forma
imediata de ajudar.

## O que ele responde

1. Quais são as escolas da minha cidade, por rede e etapa (creche,
   pré-escola, fundamental, médio)?
2. Como está o IDEB da rede municipal e estadual da minha cidade, e como
   evoluiu entre os ciclos?
3. Quantas escolas da cidade têm biblioteca, laboratório, quadra, internet
   e acessibilidade — com percentual e denominador declarados?
4. Quantos alunos, turmas e professores tem a escola X?
5. Como está a educação da minha cidade, numa resposta só — rede de
   escolas, matrículas, docentes, IDEB e infraestrutura?
6. Como a educação da minha cidade se compara à de outra, no mesmo ano
   e recorte, com o porte declarado e sem ranking?
7. Quantos alunos aprovam, reprovam e abandonam a escola na minha
   cidade, por rede e etapa?
8. Onde a rede escolar da minha cidade está mais pressionada — alunos
   por turma e por professor, por rede e etapa, sem prometer vaga?
9. Onde a trajetória do aluno aperta na minha cidade ao trocar de
   etapa ou de rede, e como isso se compara a cidades do mesmo porte?
10. Onde fica a escola com este nome — sem eu saber a cidade — e como
    ela é (rede, etapas, IDEB)?
11. Estou entre duas (ou até cinco) escolas para meu filho: como elas
    se comparam lado a lado, sem ranking, e o que eu pergunto em cada
    visita?
12. Quais escolas da minha cidade mais avançaram no IDEB entre os
    dois ciclos mais recentes — com que cobertura, e o que o
    conselho escolar deveria perguntar sobre esse avanço?
13. Quais escolas da minha cidade declararam não ter biblioteca,
    laboratório, quadra, internet ou acessibilidade — de quantas
    que declararam, e o que eu peço à secretaria e ao conselho?
14. Qual é o tamanho das turmas na minha cidade — a mediana entre
    escolas, as faixas e a diferença por rede e etapa, com que
    denominador, e o que eu pergunto à escola e ao conselho?
15. Como está a inclusão na minha cidade — quantas matrículas de
    educação especial, em classe comum ou exclusiva, quantas
    escolas declaram oferecer AEE e acessibilidade, com que
    denominador, e o que eu pergunto à secretaria e ao conselho?

Ferramentas: `escolas_da_cidade`, `ficha_da_escola`,
`buscar_escola_por_nome` (busca nacional pelo nome da escola, sem
precisar saber a cidade: todos os termos do nome presentes sem acento
nem caixa, só escolas em atividade no Censo mais recente,
desambiguação por cidade/UF/rede e ficha simples com rede, etapas,
matrículas declaradas, IDEB mais recente divulgado por etapa e
rendimento do município/rede rotulado como agregado; faltante nunca
vira zero e a ordem é por semelhança do nome, nunca por qualidade —
responde sobre a base leve com o
diretório de busca e sobre a completa),
`comparar_escolas_da_familia` (compara de 2 a 5 escolas pelo nome,
com cidade/UF na entrada — `"Escola Municipal Alfa, Vitória/ES"` — ou
código INEP para desambiguar; nome ambíguo devolve as candidatas e
nenhuma escola é escolhida sozinha. Quadro lado a lado na ordem
informada, sem ranking nem recomendação de matrícula: rede, etapas,
matrículas, IDEB por etapa com ano e cobertura do município,
rendimento do município/rede rotulado como agregado, infraestrutura
declarada, alunos por turma/docente e contexto da rede, cada
indicador com ano, cobertura e faltantes — faltante nunca vira zero.
Diferença contra a primeira escola só quando comparável, com a recusa
declarada. Termina com perguntas práticas para visitar cada escola
(fato da fonte, lacuna da fonte e pergunta sugerida: biblioteca,
laboratórios, acessibilidade, turmas e vagas, transporte, merenda e
o que a fonte não mostra) e um cartão textual compartilhável com
anos, limites e links; responde sobre a base leve e sobre a
completa),
`escolas_que_avancaram_cidade` (escolas com maior avanço de IDEB
entre os dois ciclos mais recentes com divulgação na cidade, por
etapa e rede, e as com queda, ordenadas só pela variação, sem
ranking de qualidade nem recomendação de matrícula; denominador
explícito — universo, comparáveis, excluídas e motivo —, cobertura
com limiar declarado e alerta abaixo dele, rendimento do
município/rede rotulado como agregado, infraestrutura declarada e
movimento da rede no mesmo período ao lado de cada escola; escola
sem IDEB num dos ciclos fica fora e é contada, ausência nunca vira
zero nem queda; cartão compartilhável com cidade, etapa, ciclos,
cobertura, fonte e links, e roteiro de perguntas para o conselho
escolar e a sociedade civil entenderem o avanço, não só celebrá-lo;
responde sobre a base leve com o diretório ampliado e sobre a
completa, e asset leve anterior declara a parcialidade),
`escolas_sem_itens_essenciais_cidade` (lista
citável das escolas em atividade sem itens essenciais declarados
no Censo mais recente, por item da lista declarada — biblioteca,
laboratórios de informática e de ciências, quadra, internet,
banda larga, água potável, banheiro acessível e acessibilidade
com algum recurso listado —, por rede e etapa, com filtro de
rede/etapa/item; cada item com universo, escolas que declararam,
com/sem o item, sem declaração, cobertura de declaração com
limiar declarado e percentual sem o item entre as que declararam,
e quebra por rede e por etapa. Quem declarou não ter vai separado
de quem não declarou — ausência de declaração nunca vira "não
tem" —, em ordem alfabética neutra, sem ranking de qualidade nem
recomendação de matrícula; cartão compartilhável com denominador,
limites, fonte e links, e roteiro de cobrança para
secretaria/conselho com fato da fonte, lacuna da fonte e
documento a pedir; responde sobre a base leve e sobre a completa,
e asset leve anterior declara a parcialidade mantendo o
denominador do agregado, sem nomear escola),
`tamanho_das_turmas_cidade` (distribuição entre escolas em
atividade da média de alunos por turma de cada escola —
matrículas totais / turmas declaradas da educação básica
inteira —, com mediana, percentis 25/75, razão pareada e faixas
declaradas, por rede e etapa, com filtro de rede/etapa; cada
recorte com universo, escolas no cálculo, fora do cálculo por
motivo e cobertura com limiar declarado. A unidade é a escola,
não o tamanho de cada turma nem a turma de um aluno, e turmas
são totais da escola, não por etapa nem por turno: por etapa
vai a média total das escolas que a oferecem, sem tamanho de
turma da etapa inventado; ausência nunca vira zero, sem
ranking nem recomendação de matrícula e matrícula por turma
não é vaga livre. Cartão compartilhável de até 700 caracteres,
roteiro de perguntas para famílias e conselho, evolução entre
anos do Censo acumulados na base completa e exportação
Markdown/CSV; responde sobre a base leve e sobre a completa
com os mesmos números, e asset leve anterior declara a
parcialidade mantendo o denominador do agregado),
`inclusao_educacao_especial_cidade` (matrículas de educação
especial e AEE só em agregados por cidade, rede e etapa do Censo
mais recente, com filtro de rede/etapa: total, classe comum e
classe exclusiva com percentual sobre o pareado, escolas com
alguma matrícula de educação especial, AEE oferecido/não
oferecido/sem informação — também entre as escolas com alguma
matrícula de educação especial —, docentes de educação especial
e alunos por docente pareado, e contexto de acessibilidade
declarada (sala de recursos multifuncionais, classe especial
exclusiva, material pedagógico para educação especial, banheiro
acessível, rampas, elevador, pisos táteis e sinalização), sempre
com denominador pareado, cobertura de declaração com limiar e
ausência nunca virando zero; sem identificar aluno ou escola,
sem diagnóstico, lista de escolas "inclusivas" nem recomendação
de matrícula, e AEE declarado não garante vaga nem atendimento.
Cartão compartilhável de até 700 caracteres, roteiro de
perguntas para famílias e conselho (fato da fonte, lacuna da
fonte, documento a pedir e pergunta sugerida), evolução entre
anos do Censo acumulados na base completa e exportação
Markdown/CSV; responde sobre a base leve com os agregados de
inclusão por município/rede/etapa — matrículas de educação
especial por escola não entram no diretório leve — e sobre a
completa com os mesmos números; asset leve anterior declara a
parcialidade, mantém universo, denominador e o contexto de
acessibilidade já agregado e não estima número de inclusão),
`ideb_da_cidade`, `infraestrutura_escolar`, `raio_x_educacao_cidade`
(combinada: escolas por rede e etapa, matrículas/docentes/turmas, IDEB
por etapa e rede com cobertura de escolas e infraestrutura com
denominador explícito; falha numa seção sai parcial com o motivo, sem
derrubar as outras), `comparar_educacao_cidades` (2 a 5 cidades no
mesmo ano de Censo e de IDEB, na ordem informada e sem ranking;
diferença contra a primeira cidade só quando os dois lados têm o
valor — faltante recusa a diferença, com o motivo),
`evolucao_ideb_cidade` (série por etapa e rede entre ciclos, variação
em pontos com a cobertura de escolas com IDEB divulgado ao lado;
ciclo sem divulgação recusa a variação, nunca vira zero),
`rendimento_escolar_cidade` (aprovação, reprovação e abandono em
percentual por rede e etapa, com ano e denominador declarados — o
denominador é a matrícula com situação informada —, taxa de não
resposta quando a fonte a traz e taxa faltante sem o campo, nunca
zero; a seção correspondente também entra no raio-x),
`pressao_por_vagas_cidade` (alunos por turma e por docente em razão
pareada, tamanho médio/mediano das escolas, percentual acima da
mediana da cidade, concentração das matrículas e infraestrutura do
grupo mais pressionado, por rede e etapa no mesmo ano do Censo, com
denominador explícito e diferença entre redes recusada sem
denominador; matrícula por turma não é vaga livre e turmas/docentes
são totais da escola, não por etapa) e `caminho_do_aluno_cidade`
(funil de matrículas por etapa e rede, escolas que oferecem cada
etapa, razão entre etapas bruta e ajustada pela duração regular,
continuidade na mesma escola e na mesma rede, IDEB e rendimento com
cobertura e comparação com cidades do mesmo porte na base local, sem
ranking; matrícula por etapa não é coorte acompanhada nem vaga
livre) e `cobertura_e_metodologia`,
com 8 roteiros prontos no código da main ("Escolas da minha
cidade", "Como está a educação da minha cidade", "Comparar
escolas para a família", "Escolas que avançaram na cidade",
"Escolas sem itens essenciais na cidade", "Tamanho das turmas
na cidade", "Inclusão e educação especial na cidade" e
"Comparar a educação entre cidades"; a versão publicada
0.16.0 tem os sete primeiros menos o de inclusão) e o pacote
genérico dos irmãos ligado: exportação Markdown/CSV (`formato`), pedido
de estrela uma vez por sessão e `cruzamento_sugerido` nas respostas com
município.

## Painel visual da cidade (na main, sem release)

Em cliente com suporte a MCP Apps, o raio-x da cidade, os itens
essenciais e a inclusão abrem um painel visual autocontido
(recurso `ui://`, sem script, estilo ou fonte externos e sem
rastreamento): seletores de cidade/UF/rede/etapa, IDEB com ano
e cobertura, infraestrutura e itens essenciais com percentual
e denominador, e os agregados de inclusão com classe
comum/exclusiva, AEE e acessibilidade — sempre os números que
a ferramenta declarou, com fonte, período, denominador e
limites visíveis, estado vazio honesto e botão para copiar o
cartão textual exatamente como veio. O painel não calcula
número novo, não faz ranking nem recomendação, e ausência de
IDEB divulgado nunca aparece como zero. Cliente sem MCP Apps
recebe a mesma resposta completa em texto/JSON, com exportação
Markdown/CSV: o painel é apresentação, não fonte. Limitação
declarada: ainda não provado em cliente MCP Apps real; o
documento é testado offline e a renderização é exercitada com
respostas reais da fixture.

## Primeira consulta: base leve

Sem base local, a primeira consulta baixa **uma única vez** a base
leve por município/rede/etapa — asset da release (~16,5 MB na edição
de 2025 publicada na 0.10.0; com o diretório de busca por nome da
0.11.0, ~24,9 MB medidos na mesma edição, contra ~840 MB do pipeline
completo), com SHA-256 conferido contra o manifesto — e guarda em
`dados/escolas-leve.db`. Agregados por município e o diretório leve
das escolas em atividade do Censo mais recente (nome, cidade/UF, rede,
etapas, matrículas, docentes, turmas, infraestrutura declarada e IDEB
dos dois ciclos mais recentes divulgados por etapa) para a busca por
nome, a comparação de escolas da família, as escolas que avançaram,
as escolas sem itens essenciais e o tamanho das turmas;
nenhum microdado de aluno. Resumo de escolas por
rede/etapa, busca por nome com ficha simples, comparação de escolas
da família, escolas que avançaram, escolas sem itens essenciais,
tamanho das turmas, inclusão e educação especial (agregados
por município/rede/etapa; matrículas de educação especial por
escola não entram no diretório), IDEB, evolução, taxas de
rendimento, infraestrutura,
raio-x e comparação entre cidades respondem sobre ela, com os mesmos
números da base completa; lista nominal de escolas da cidade, ficha
completa da escola, pressão por vagas e caminho do aluno exigem a
base completa, com recusa declarada. Asset leve antigo, sem o
diretório de busca, continua válido para as consultas de cidade e a
busca por nome nele recusa com instrução; asset com o diretório, mas
anterior à comparação de escolas, responde a comparação declarando
infraestrutura e pressão por escola indisponíveis nessa base, sem
estimar nada do agregado, e nos itens essenciais e no tamanho
das turmas mantém o denominador do agregado sem nomear escola
nem estimar distribuição; asset anterior às
escolas que avançaram,
sem o IDEB do ciclo anterior por escola, declara a parcialidade e
não calcula avanço nenhum a partir do agregado; asset anterior
aos agregados de inclusão responde a inclusão declarando a
parcialidade, com universo, denominador e contexto de
acessibilidade já agregado, sem estimar número de educação
especial — o asset novo com esses agregados acompanha a
próxima release. Toda resposta
declara em
`fonte.base`
qual base respondeu e a edição dos dados; falha de download é erro
claro com o caminho manual, nunca número inventado.
`ESCOLA_DA_MINHA_CIDADE_BASE_LEVE=0` desliga o download automático.
Desenho, conteúdo, integridade e processo de release:
[docs/base-leve.md](docs/base-leve.md).

## Como gerar a base completa local

Não há API de consulta por escola nem chave: os dados vêm dos arquivos
anuais oficiais do INEP, baixados uma vez para a sua máquina. A base
completa, quando presente, tem precedência sobre a base leve.

```bash
escola-da-minha-cidade-atualizar
```

O comando baixa o Censo Escolar, os seis arquivos do IDEB e as taxas
de rendimento por município da edição mais recente (cerca de 840 MB
somados na edição de 2025, com retomada se a conexão cair), valida o
schema de cada arquivo — divergência aborta a carga inteira, nunca
carrega pela metade —, conta descartes por motivo e publica a base
SQLite em `dados/escolas.db` de forma atômica, preservando os anos já
acumulados. Os ZIPs ficam em `dados/cache-inep/` para a próxima
rodada. Opções: `--ano-censo`, `--ano-ideb`, `--ano-rendimento`,
`--destino`, `--censo-zip`/`--ideb-dir`/`--rendimento-arquivo` para
arquivos já baixados, `--sem-censo`/`--sem-ideb`/`--sem-rendimento` e
`--recriar`. O download das taxas foi conferido contra o arquivo real
da edição de 2025 (32,9 MB, 5.571 municípios, 76.605 registros; o
arquivo não traz a taxa de não resposta, e a ausência é declarada):
[docs/validacao-taxas-rendimento.md](docs/validacao-taxas-rendimento.md).
Sem a base completa gerada, a primeira consulta usa a base leve
(seção acima); sem nenhuma das duas — download desligado ou falhado —,
as ferramentas explicam como gerar em vez de inventar número. Para
apontar outra base: `ESCOLA_DA_MINHA_CIDADE_BASE=/caminho/escolas.db`.

Só agregados por escola/município entram na base: das tabelas do Censo,
apenas cadastro, situação, matrículas, docentes, turmas e
infraestrutura por escola. Microdados de aluno nunca são baixados.

## Instalação e clientes

Sem base local, a primeira consulta baixa a base leve (seção acima);
para a base completa, gere antes e, nas configurações abaixo, troque
`/caminho/para/escolas.db` pelo caminho da base gerada e garanta o `uvx` no
PATH que o cliente enxerga. Na primeira execução o `uvx` baixa o pacote do
PyPI; depois usa o cache local.

### Compatibilidade

Clientes efetivamente testados pelo projeto:

| Cliente | Transporte | Versão e data do teste | O que foi provado | Limitações conhecidas |
|---|---|---|---|---|
| Codex | stdio | codex-cli 0.164.0-alpha.9, 26/12/2026 | Reconheceu a configuração `config.toml` abaixo (`codex mcp list`/`get`, servidor habilitado) | Sem sessão autenticada do modelo: a conversa completa não foi verificada (ver abaixo) |

A consulta foi conferida em 26/12/2026 pelo protocolo MCP, com o mesmo
comando, argumentos e variável das configurações abaixo: o servidor
(versão 0.5.0, via `uvx`) listou as 8 ferramentas e os 3 roteiros e
respondeu `cobertura_e_metodologia` sem base local gerada, com a instrução
de geração e o bloco `fonte`, sem inventar número. Isso prova o servidor e
a configuração; não prova a conversa dentro de um cliente, que depende de
sessão autenticada de cada um, nem uma consulta sobre a base real, que
exige o download dos arquivos do INEP.

Cursor e VS Code têm configuração pronta abaixo, seguindo o padrão dos
projetos irmãos, mas ainda **não foram testados** neste projeto e por isso
não entram na tabela. Se você usar um cliente fora da tabela, conte o
resultado nas issues: é assim que um cliente entra nela, com versão e data
reais.

**Codex (stdio, testado).** Em `~/.codex/config.toml`:

```toml
[mcp_servers.escola-da-minha-cidade]
command = "uvx"
args = ["escola-da-minha-cidade-mcp"]
env = { ESCOLA_DA_MINHA_CIDADE_BASE = "/caminho/para/escolas.db" }
```

**Cursor (stdio, não testado).** Em `~/.cursor/mcp.json` (todos os projetos)
ou `.cursor/mcp.json` (um projeto):

```json
{
  "mcpServers": {
    "escola-da-minha-cidade": {
      "command": "uvx",
      "args": ["escola-da-minha-cidade-mcp"],
      "env": { "ESCOLA_DA_MINHA_CIDADE_BASE": "/caminho/para/escolas.db" }
    }
  }
}
```

**VS Code (stdio, não testado).** O VS Code atual lê o formato portátil
`mcpServers` de `~/.copilot/mcp-config.json` (todos os espaços de trabalho)
ou de `.mcp.json` na raiz do projeto (compartilhável com a equipe):

```json
{
  "mcpServers": {
    "escola-da-minha-cidade": {
      "type": "stdio",
      "command": "uvx",
      "args": ["escola-da-minha-cidade-mcp"],
      "env": { "ESCOLA_DA_MINHA_CIDADE_BASE": "/caminho/para/escolas.db" }
    }
  }
}
```

## Uso com Docker

A cada release, uma imagem é publicada no GitHub Container Registry
(`ghcr.io/gersonfreire/escola-da-minha-cidade-mcp`, para amd64 e
arm64), então não é preciso instalar Python. O padrão da imagem é
stdio: o contêiner roda com `-i`, sem porta publicada; o HTTP
protegido é opt-in (seção abaixo).

A imagem **não embute a base de escolas**: a base é gerada na sua
máquina a partir dos dados abertos do INEP (licença CC BY 4.0 pela
Portaria INEP nº 496/2021, com citação da fonte; ver
[docs/validacao-real-inep.md](docs/validacao-real-inep.md)). Gere a
base num
volume, uma vez, e monte o mesmo volume ao subir o servidor:

```bash
# 1. Gerar (e, nas edições seguintes, atualizar) a base no volume
docker run --rm -v escola-da-minha-cidade-dados:/dados \
  ghcr.io/gersonfreire/escola-da-minha-cidade-mcp:latest \
  escola-da-minha-cidade-atualizar --destino /dados/escolas.db

# 2. Servidor MCP via stdio, lendo a base do volume
docker run --rm -i -v escola-da-minha-cidade-dados:/dados \
  ghcr.io/gersonfreire/escola-da-minha-cidade-mcp:latest
```

A imagem já define
`ESCOLA_DA_MINHA_CIDADE_BASE=/dados/escolas.db` (por isso o download
automático da base leve não dispara nela: caminho configurado tem
precedência e, se a base completa não estiver no volume, o erro aponta
o caminho manual), e os ZIPs baixados do
INEP ficam em cache no volume (`/dados/cache-inep`), para a próxima
atualização não baixar tudo de novo. Quem preferir montar uma pasta do
hospedeiro no lugar do volume nomeado
(`-v /caminho/para/dados:/dados`) precisa garantir escrita para o
usuário do contêiner (uid 10001).

## Modo HTTP protegido (opcional)

O padrão continua stdio, para clientes locais. Para expor o
conector a outras pessoas — por exemplo, um conector personalizado que
fala `streamable-http` —, suba o mesmo servidor em HTTP:

```bash
MCP_TRANSPORT=http escola-da-minha-cidade-mcp
# equivalente: escola-da-minha-cidade-mcp --transporte http
```

Por padrão ele escuta só em `127.0.0.1:8000`, com o endpoint MCP em
`/mcp` e a rota aberta `GET /health` (status, versão e se a base está no
lugar — nunca caminho nem credencial). As dezessete ferramentas do código da main respondem
igual ao stdio, sobre a base local de quem opera, e são só de leitura:
quem chama não escreve nada.

**Proteção.** Fora da máquina local (`MCP_HOST` diferente de `127.0.0.1`),
o servidor **se recusa a iniciar** sem uma destas proteções, salvo
dispensa explícita (`MCP_PERMITIR_SEM_AUTENTICACAO=1`, para quem já
protege de outro jeito, como uma rede privada):

- `MCP_TOKENS_POR_USUARIO`: um token por pessoa, no formato
  `nome=token,outra=token`, exigido como `Authorization: Bearer <token>`.
  Cada nome identifica quem chamou dentro do processo (o pedido de
  estrela conta por pessoa) e revogar alguém é tirar a entrada dela e
  reiniciar, sem trocar o token das outras. No máximo 100 tokens
  nomeados.
- `MCP_TOKEN`: um token compartilhado, também como
  `Authorization: Bearer <token>`, para clientes que permitem configurar
  cabeçalhos. Sem identidade por pessoa.
- `MCP_SEGREDO_URL`: caminho secreto; o endpoint passa a ser
  `/mcp/<segredo>`, para clientes que não enviam cabeçalho de
  autenticação próprio. Trate a URL completa como uma senha. Também sem
  identidade por pessoa.
- **OAuth 2.1** (`MCP_OAUTH_ISSUER` + `MCP_OAUTH_RESOURCE`): para quem
  já tem um servidor de autorização (provedor de identidade), este
  servidor atua como *resource server*: valida o access token JWT
  enviado como `Authorization: Bearer <token>` contra o JWKS do emissor
  (descoberto nos metadados dele, ou em `MCP_OAUTH_JWKS_URL`) e publica
  os metadados do recurso protegido (RFC 9728) em
  `/.well-known/oauth-protected-resource`, para o cliente descobrir onde
  se autenticar. `MCP_OAUTH_RESOURCE` é a URL pública canônica do
  endpoint e a audiência exigida no token; `MCP_OAUTH_SCOPES` pode
  exigir escopos de todo token. Não há servidor de autorização, contas
  nem cobrança aqui: OAuth é só autenticação, quem entra chama as
  mesmas ferramentas, e o modo local/stdio continua gratuito e
  completo, sem OAuth nenhum. Exemplo:

  ```bash
  MCP_TRANSPORT=http MCP_HOST=0.0.0.0 \
  MCP_OAUTH_ISSUER="https://login.exemplo.com.br" \
  MCP_OAUTH_RESOURCE="https://mcp.exemplo.com.br/mcp" \
  escola-da-minha-cidade-mcp
  ```

Token e caminho secreto podem ser usados juntos; nesse caso, os dois são
exigidos. OAuth convive com os tokens estáticos: qualquer credencial
válida entra, o que permite migrar sem desligar quem já usa token. Cada valor precisa ter pelo menos 16 caracteres, mas para uso
público gere pelo menos 32 bytes aleatórios —
`python -c "import secrets; print(secrets.token_urlsafe(32))"` —; valores
mais curtos geram aviso na inicialização. Com caminho secreto, o log de
acesso do processo fica desligado para o segredo não ir parar nos logs.
A fonte (INEP) continua sem chave nem cadastro: o token protege o
servidor de quem opera, não é credencial da fonte.

**Limites declarados:** no máximo 1.000 sessões HTTP, 30 minutos de
ociosidade por sessão, corpo de requisição MCP de até 4 MiB e 100 tokens
nomeados. Não há limite de taxa nem cota por pessoa neste modo protegido
(a demonstração pública abaixo tem os dois, no próprio processo), nem servidor de
autorização próprio (o OAuth valida tokens de um emissor externo; token
opaco, sem assinatura verificável, não é aceito): quem expõe o servidor
publicamente termina HTTPS num proxy confiável,
aplica limite de taxa e alertas nele e define `MCP_ALLOWED_HOSTS` com o
domínio público (validação de Host/Origin contra DNS rebinding). O
detalhe, com o plano de resposta a incidentes, está em
[docs/seguranca-http.md](docs/seguranca-http.md). Ainda não foi testado
numa conversa completa dentro de um cliente HTTP de verdade; a
verificação é por testes sem internet sobre o app ASGI
(`tests/test_http.py`).

Com Docker, o HTTP é opt-in na mesma imagem (o padrão da imagem segue
stdio): publique a porta, escute em `0.0.0.0` dentro do contêiner e
defina a proteção:

```bash
docker run -d -p 8000:8000 -v escola-da-minha-cidade-dados:/dados \
  -e MCP_TRANSPORT=http -e MCP_HOST=0.0.0.0 \
  -e MCP_TOKENS_POR_USUARIO="ana=<token-longo-e-aleatorio>" \
  ghcr.io/gersonfreire/escola-da-minha-cidade-mcp:latest
curl http://127.0.0.1:8000/health
```

Variáveis do modo HTTP: `MCP_TRANSPORT` (`stdio`, padrão, ou `http`),
`MCP_HOST` (padrão `127.0.0.1`), `PORT` ou `MCP_PORT` (padrão 8000),
`MCP_HTTP_PATH` (padrão `/mcp`), `MCP_TOKENS_POR_USUARIO`, `MCP_TOKEN`,
`MCP_SEGREDO_URL`, `MCP_OAUTH_ISSUER`, `MCP_OAUTH_RESOURCE`,
`MCP_OAUTH_JWKS_URL`, `MCP_OAUTH_SCOPES`, `MCP_OAUTH_ALGORITHMS`,
`MCP_ALLOWED_HOSTS`, `MCP_PERMITIR_SEM_AUTENTICACAO` e as da
demonstração abaixo.

### Demonstração pública somente leitura (código pronto, nada hospedado)

Decisão registrada em [docs/demonstracao.md](docs/demonstracao.md)
(#13): o modo demonstração existe e é testado, mas **nenhum endpoint
está hospedado e nenhum custo foi contratado** — hospedar exige
decisão nova, com provedor, valor e teto mensal aprovados antes.
Não há URL pública para colar hoje; a primeira experiência continua
sendo a instalação local (gratuita e completa) com a base leve
baixada na primeira consulta.

Para quem um dia operar a demonstração, ela é deliberadamente menor
que o modo local: `MCP_DEMONSTRACAO=1` com `MCP_TRANSPORT=http`,
sem chave, conta ou cadastro (incompatível com token, caminho
secreto e OAuth), somente leitura sobre a base leve
pré-provisionada — recusa iniciar sem ela ou sobre a base completa,
e nenhuma chamada de visitante baixa base nem escreve em disco —,
com limite de 30 requisições/minuto por origem e teto de 50.000
requisições/mês no próprio processo (`429` com `Retry-After` ao
estourar; configuráveis em `MCP_DEMONSTRACAO_LIMITE_POR_MINUTO` e
`MCP_DEMONSTRACAO_TETO_MENSAL`, nunca ilimitados), corpo de até
256 KiB, no máximo 100 sessões, `/health` aberto fora dos tetos e
nenhum dado pessoal gravado. Ferramenta que exige a base completa
declara a parcialidade, e toda resposta traz o campo
`demonstracao` com os limites e o caminho para a instalação local
completa, sem disponibilidade garantida.

## Limitações declaradas desde o dia um

- **ENEM fora do MVP.** O INEP não calcula nem divulga ENEM por escola
  desde a edição de 2015, e não há arquivo oficial agregado por escola ou
  município. Média por escola calculada por terceiros a partir de
  microdados de participante não é divulgação oficial — e microdados de
  aluno nunca entram neste projeto. Se um dia houver divulgação oficial
  agregada, a ferramenta volta como item de roadmap com validação própria.
- **Dado anual/bienal.** Censo Escolar e taxas de rendimento são
  anuais; IDEB é bienal. Toda resposta declara o ano do dado; nada de
  fingir tempo real.
- **Denominador das taxas de rendimento.** Aprovação, reprovação e
  abandono somam 100% das matrículas com situação informada
  (aprovado + reprovado + abandono); matrícula sem situação informada
  fica fora do denominador e aparece na taxa de não resposta, quando
  a planilha a traz. EJA e classe especial ficam fora do cálculo da
  fonte, e taxa faltante (`--`) nunca vira zero.
- **Sem ranking injusto.** IDEB reflete contexto socioeconômico,
  seletividade e participação, não só a escola. O produto não ordena
  escolas por "qualidade" nem produz lista de "melhores escolas"; cada
  indicador vem com o contexto que o limita, e escola sem IDEB divulgado
  é dita assim — nunca vira zero.
- **Sem endereço, bairro ou CEP** na tabela de escola do Censo 2025:
  filtro por bairro e "perto de mim" são inviáveis com esta fonte.
- **Só agregados por escola/município.** Nenhum dado de aluno é ingerido
  ou redistribuído. A base bruta e a completa ficam fora do
  repositório; a única base derivada publicada é a leve por
  município/rede/etapa com o diretório de busca por nome (asset da
  release, sem microdado de aluno).
  Os dados abertos do INEP estão sob CC BY 4.0 (Portaria INEP
  nº 496/2021), com citação da fonte nas respostas
  ([docs/validacao-real-inep.md](docs/validacao-real-inep.md),
  [docs/base-leve.md](docs/base-leve.md)).
- **Escola paralisada/extinta não é escola aberta.** As consultas filtram
  pela situação de funcionamento e declaram o filtro.

## Fonte

Arquivos oficiais anuais do INEP, gratuitos e sem chave: microdados do
Censo Escolar (tabelas agregadas por escola), resultados do IDEB por
escola e município e a planilha das Taxas de Rendimento Escolar por
município. Não há API de consulta por escola: como no projeto
irmão Preço na Bomba, o desenho é pipeline de ingestão + base local
SQLite, com validação de schema a cada carga — divergência aborta a carga
inteira, nunca carrega pela metade. Medições do spike: Censo 2025 com
214.192 escolas em 5.571 municípios; IDEB com série histórica no mesmo
arquivo (anos iniciais/finais desde 2005, ensino médio desde 2017).
Detalhes em [docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md).

## Onde o projeto aparece

- **Página dos projetos:** https://gersonfreire.github.io/ — vitrine dos quatro servidores MCP de dados abertos
- **Registro oficial de servidores MCP:** `io.github.gersonfreire/escola-da-minha-cidade-mcp` (versão atual publicada)
- **Glama:** nota A na avaliação do diretório — https://glama.ai/mcp/servers/gersonfreire/escola-da-minha-cidade-mcp
- **LightNow:** https://lightnow.ai/servers/io.github.gersonfreire/escola-da-minha-cidade-mcp

Downloads e clones incluem automação de diretórios e instaladores;
não são contagem de usuários.


## Projetos irmãos

Este projeto faz parte de um conjunto de quatro servidores MCP do mesmo
mantenedor, ligados pelo **código IBGE do município** (e, onde existe,
pelo CNPJ). Os quatro citam-se mutuamente; nenhum servidor chama o outro
— quem cruza é o assistente, com os conectores instalados lado a lado.

| Projeto | Responde |
|---|---|
| **Escola da Minha Cidade** (este) | Como estão as escolas e o IDEB da cidade (INEP) |
| **[Portal da Transparência](https://github.com/gersonfreire/mcp-portal-transparencia)** | Quanto o governo federal gastou, a quem pagou e com que sanções (CGU) |
| **[Preço na Bomba](https://github.com/gersonfreire/preco-na-bomba-mcp)** | Quanto custa abastecer e cozinhar na cidade, por posto e semana (ANP) |
| **[SICONFI — minha cidade fiscal](https://github.com/gersonfreire/siconfi-mcp)** | Quanto a prefeitura e o estado arrecadaram e gastaram (Tesouro Nacional) |

Com os quatro instalados, dá para responder perguntas que nenhum responde
sozinho:

- "Quanto a União repassou para a educação da minha cidade — e como está
  o IDEB da rede municipal?"
- "A prefeitura gasta quanto por aluno? E a infraestrutura das escolas
  acompanha?"
- "A cidade onde o botijão é mais barato também tem boas escolas?"

Respostas com município trazem o bloco `cruzamento_sugerido` com o código
IBGE e as consultas sugeridas nos projetos irmãos.

## Convenções

As mesmas dos projetos irmãos: bloco `fonte` em toda resposta (inclusive
erro), ano do dado e parcialidade declarados, denominador explícito em
todo percentual, exportação Markdown/CSV com a fonte dentro do conteúdo
e parcialidade sinalizada no envelope e no conteúdo, descrições de
ferramentas com teto testado e pedido de estrela discreto na quinta
resposta com sucesso, uma vez por sessão — exportação e erro não contam,
e `ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA=0` desliga.

## Licença

MIT. Veja [LICENSE](LICENSE).
