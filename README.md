<!-- mcp-name: io.github.gersonfreire/escola-da-minha-cidade-mcp -->

# Escola da Minha Cidade — escolas e IDEB (dados abertos do INEP)

Pergunte ao seu assistente como estão as escolas da sua cidade — com fonte,
ano do dado e contexto, sem ranking injusto.

Servidor MCP (Model Context Protocol) sobre os dados abertos do INEP: Censo
Escolar e IDEB por escola, rede e município. Projeto independente e não
oficial, sem vínculo com o INEP.

> **Estado atual: em desenvolvimento, ainda não publicado.** O spike de
> validação da fonte está concluído ([docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md)):
> Censo Escolar e IDEB sustentam o MVP. O próximo passo é o pipeline de
> ingestão com base local. Veja o [ROADMAP.md](ROADMAP.md).

Se este projeto for útil para você, **dê uma estrela no repositório**:
https://github.com/gersonfreire/escola-da-minha-cidade-mcp — é o sinal mais
simples de que vale continuar.

## O que ele vai responder (MVP)

1. Quais são as escolas da minha cidade, por rede e etapa (creche,
   pré-escola, fundamental, médio)?
2. Como está o IDEB da rede municipal e estadual da minha cidade, e como
   evoluiu entre os ciclos?
3. Quantas escolas da cidade têm biblioteca, laboratório, quadra, internet
   e acessibilidade — com percentual e denominador declarados?
4. Quantos alunos, turmas e professores tem a escola X?

Ferramentas planejadas do MVP: `escolas_da_cidade`, `ficha_da_escola`,
`ideb_da_cidade`, `infraestrutura_escolar` e `cobertura_e_metodologia`,
com 3 roteiros prontos ("Escolas da minha cidade", "Como está a educação
da minha cidade" e "Comparar a educação entre cidades"). Hoje o servidor
expõe apenas `cobertura_e_metodologia`, que declara o estado do projeto
e as limitações da fonte — já com o pacote genérico dos irmãos ligado:
exportação Markdown/CSV (`formato`), pedido de estrela uma vez por
sessão e `cruzamento_sugerido` nas respostas com município.

## Limitações declaradas desde o dia um

- **ENEM fora do MVP.** O INEP não calcula nem divulga ENEM por escola
  desde a edição de 2015, e não há arquivo oficial agregado por escola ou
  município. Média por escola calculada por terceiros a partir de
  microdados de participante não é divulgação oficial — e microdados de
  aluno nunca entram neste projeto. Se um dia houver divulgação oficial
  agregada, a ferramenta volta como item de roadmap com validação própria.
- **Dado anual/bienal.** Censo Escolar é anual; IDEB é bienal. Toda
  resposta declara o ano do dado; nada de fingir tempo real.
- **Sem ranking injusto.** IDEB reflete contexto socioeconômico,
  seletividade e participação, não só a escola. O produto não ordena
  escolas por "qualidade" nem produz lista de "melhores escolas"; cada
  indicador vem com o contexto que o limita, e escola sem IDEB divulgado
  é dita assim — nunca vira zero.
- **Sem endereço, bairro ou CEP** na tabela de escola do Censo 2025:
  filtro por bairro e "perto de mim" são inviáveis com esta fonte.
- **Só agregados por escola/município.** Nenhum dado de aluno é ingerido
  ou redistribuído. A base bruta fica fora do repositório; a licença de
  redistribuição da base derivada ainda será confirmada antes de qualquer
  publicação de dataset.
- **Escola paralisada/extinta não é escola aberta.** As consultas filtram
  pela situação de funcionamento e declaram o filtro.

## Fonte

Arquivos oficiais anuais do INEP, gratuitos e sem chave: microdados do
Censo Escolar (tabelas agregadas por escola) e resultados do IDEB por
escola e município. Não há API de consulta por escola: como no projeto
irmão Preço na Bomba, o desenho é pipeline de ingestão + base local
SQLite, com validação de schema a cada carga — divergência aborta a carga
inteira, nunca carrega pela metade. Medições do spike: Censo 2025 com
214.192 escolas em 5.571 municípios; IDEB com série histórica no mesmo
arquivo (anos iniciais/finais desde 2005, ensino médio desde 2017).
Detalhes em [docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md).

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
