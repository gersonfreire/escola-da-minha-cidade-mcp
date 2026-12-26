# Changelog

Todas as mudanças relevantes deste projeto são registradas aqui, no
formato [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/), e o
versionamento segue o [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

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
