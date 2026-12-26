<!-- mcp-name: io.github.gersonfreire/escola-da-minha-cidade-mcp -->

# Escola da Minha Cidade — schools and IDEB (INEP open data)

Ask your assistant how the schools in your city are doing — with source,
data year and context, and no unfair rankings.

An MCP (Model Context Protocol) server over INEP open data: the Brazilian
School Census (Censo Escolar) and IDEB results by school, school network
and municipality. An independent, unofficial project, not affiliated with
INEP.

> **Current state: in development, not yet published.** The source
> validation spike is done ([docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md),
> in Portuguese): the School Census and IDEB support the MVP. Next step is
> the ingestion pipeline with a local database. See [ROADMAP.md](ROADMAP.md).

If this project is useful to you, **please star the repository**:
https://github.com/gersonfreire/escola-da-minha-cidade-mcp — it is the
simplest signal that it is worth continuing.

## What it will answer (MVP)

1. Which schools are in my city, by network and stage (daycare,
   preschool, elementary, high school)?
2. How is the IDEB of my city's municipal and state networks, and how has
   it evolved across cycles?
3. How many schools in the city have a library, labs, a sports court,
   internet and accessibility — with percentages and explicit
   denominators?
4. How many students, classes and teachers does school X have?

Planned MVP tools: `escolas_da_cidade`, `ficha_da_escola`,
`ideb_da_cidade`, `infraestrutura_escolar` and `cobertura_e_metodologia`,
plus 3 ready-made prompts. Today the server exposes only
`cobertura_e_metodologia`, which states the project status and the source
limitations — already with the siblings' generic package wired in:
Markdown/CSV export (`formato`), a star request once per session, and
`cruzamento_sugerido` on answers mentioning a municipality. Tool names and answers are in Portuguese, like the sibling
projects.

## Limitations stated from day one

- **ENEM is out of the MVP.** INEP has not computed or published ENEM
  results by school since the 2015 edition, and there is no official
  aggregate file by school or municipality. School averages computed by
  third parties from participant microdata are not official disclosure —
  and student microdata never enters this project. If official aggregate
  disclosure ever returns, the tool comes back as a roadmap item with its
  own validation.
- **Annual/biennial data.** The School Census is annual; IDEB is
  biennial. Every answer states the data year; no pretending it is
  real-time.
- **No unfair rankings.** IDEB reflects socioeconomic context,
  selectivity and participation, not only the school. The product does
  not rank schools by "quality" or produce "best schools" lists; every
  indicator carries its limiting context, and a school with no published
  IDEB is reported as such — never as zero.
- **No address, neighborhood or postal code** in the 2025 Census school
  table: neighborhood filters and "near me" are not feasible with this
  source.
- **Aggregates by school/municipality only.** No student-level data is
  ingested or redistributed. Raw data stays out of the repository; the
  redistribution license for the derived database will be confirmed
  before any dataset publication.
- **A suspended/closed school is not an open school.** Queries filter by
  operating status and declare the filter.

## Source

Official annual INEP files, free and keyless: School Census microdata
(tables aggregated by school) and IDEB results by school and
municipality. There is no per-school query API: like the sibling project
Preço na Bomba, the design is an ingestion pipeline plus a local SQLite
database, with schema validation on every load — a mismatch aborts the
whole load, never loads halfway. Spike measurements: 2025 Census with
214,192 schools across 5,571 municipalities; IDEB with the full
historical series in a single file (elementary stages since 2005, high
school since 2017). Details in
[docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md).

## Sibling projects

This project is one of four MCP servers by the same maintainer, linked by
the **IBGE municipality code** (and, where it exists, the CNPJ). All four
cite each other; no server calls another — the assistant does the
cross-referencing, with the connectors installed side by side.

| Project | Answers |
|---|---|
| **Escola da Minha Cidade** (this one) | How the city's schools and IDEB are doing (INEP) |
| **[Portal da Transparência](https://github.com/gersonfreire/mcp-portal-transparencia)** | How much the federal government spent, who it paid, and sanctions (CGU) |
| **[Preço na Bomba](https://github.com/gersonfreire/preco-na-bomba-mcp)** | What fuel and cooking gas cost in the city, by station and week (ANP) |
| **[SICONFI — minha cidade fiscal](https://github.com/gersonfreire/siconfi-mcp)** | How much the city hall and the state collected and spent (National Treasury) |

With all four installed, questions none of them answers alone become
answerable:

- "How much did the federal government transfer to education in my city —
  and how is the municipal network's IDEB?"
- "How much does the city hall spend per student? Does school
  infrastructure keep up?"
- "Does the city with the cheapest cooking gas also have good schools?"

Answers mentioning a municipality carry a `cruzamento_sugerido`
block with the IBGE code and suggested queries in the sibling projects.

## Conventions

The same as the sibling projects: a `fonte` (source) block in every
answer (errors included), data year and partiality declared, explicit
denominators on every percentage, Markdown/CSV export with the source
inside the content with partiality flagged in the envelope and in the
content, tool descriptions under a tested cap, and a discreet star
request on the fifth successful answer, once per session — exports and
errors do not count, and `ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA=0`
disables it.

## License

MIT. See [LICENSE](LICENSE).
