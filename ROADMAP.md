# Roadmap

Priorização por valor para o usuário × complexidade (1–5), no padrão dos
projetos irmãos. A fila é renumerada conforme os itens concluem.

## Fila

| Prioridade | Item | Tipo | Valor | Complexidade |
|---|---|---|---|---|
| 1 | Pipeline de ingestão + base local (retomada de download, validação de schema, publicação atômica) | Fundação | 5 | 3 |
| 2 | MVP: 5 ferramentas + 3 roteiros (`escolas_da_cidade`, `ficha_da_escola`, `ideb_da_cidade`, `infraestrutura_escolar`, `cobertura_e_metodologia`) | Recurso | 5 | 3 |
| 3 | Exportação Markdown/CSV | Recurso | 4 | 2 |
| 4 | Raio-x da educação da cidade | Recurso | 4 | 2 |
| 5 | Comparar cidades (porte declarado, recusa quando anos/recortes não coincidirem) | Recurso | 4 | 3 |
| 6 | Evolução da rede entre ciclos do IDEB | Recurso | 4 | 3 |
| 7 | Imagem Docker no GHCR | Adoção | 3 | 2 |
| 8 | Testar clientes MCP de verdade, com versão e data | Validação | 3 | 3 |
| 9 | HTTP protegido | Fundação | 3 | 4 |
| 10 | Doações pelo Patreon | Sustentação | 2 | 1 |
| 11 | Recursos gratuitos e pagos com OAuth (modo local gratuito e completo) | Sustentação | 3 | 5 |

## Fora do MVP, com motivo

- **ENEM por cidade/escola**: o INEP não divulga ENEM por escola desde
  2015 e não há arquivo oficial agregado; microdados de participante
  estão fora do desenho por regra do projeto. Volta como item de roadmap
  apenas se houver divulgação oficial agregada, com validação própria.
  Medição em [docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md).
- **Filtro por bairro / "perto de mim"**: a tabela de escola do Censo
  2025 não traz endereço, bairro nem CEP.

## Já feito

- Spike de validação da fonte INEP (arquivos reais do Censo Escolar 2025
  e do IDEB 2025), com o corte do ENEM registrado:
  [docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md).
- Estrutura inicial do repositório espelhando os projetos irmãos, com a
  seção "Projetos irmãos" citando os quatro projetos.
