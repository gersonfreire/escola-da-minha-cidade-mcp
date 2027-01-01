<!-- mcp-name: io.github.gersonfreire/escola-da-minha-cidade-mcp -->

[![PyPI](https://img.shields.io/pypi/v/escola-da-minha-cidade-mcp)](https://pypi.org/project/escola-da-minha-cidade-mcp/) [![Downloads](https://img.shields.io/pypi/dm/escola-da-minha-cidade-mcp)](https://pypi.org/project/escola-da-minha-cidade-mcp/) [![GitHub stars](https://img.shields.io/github/stars/gersonfreire/escola-da-minha-cidade-mcp)](https://github.com/gersonfreire/escola-da-minha-cidade-mcp) [![MIT license](https://img.shields.io/github/license/gersonfreire/escola-da-minha-cidade-mcp)](LICENSE)

# Escola da Minha Cidade — schools and IDEB (INEP open data)

[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/gersonfreire/escola-da-minha-cidade-mcp/badge)](https://securityscorecards.dev/viewer/?uri=github.com/gersonfreire/escola-da-minha-cidade-mcp)

Ask your assistant how the schools in your city are doing — with source,
data year and context, and no unfair rankings.

An MCP (Model Context Protocol) server over INEP open data: the Brazilian
School Census (Censo Escolar) and IDEB results by school, school network
and municipality. An independent, unofficial project, not affiliated with
INEP.

> **On main, not yet released** — inclusion and special
> education in the city (`inclusao_educacao_especial_cidade`,
> #12) and a visual city panel as an MCP App with a complete
> text fallback (#14): special-education enrollments and
> specialized educational support (AEE) only as aggregates by
> city/network/stage, with a paired denominator, coverage,
> declared accessibility, a card of up to 700 characters and a
> guide for families and the school council — naming no student
> or school, with no diagnosis, no list of "inclusive" schools
> and no enrollment recommendation. The panel reads the city
> x-ray, the essential items and inclusion without computing
> any new number, with source, denominator and limits visible;
> clients without MCP Apps get the same answer as text. The
> code on main has seventeen tools and eight prompts; the
> published version remains 0.16.0 below, with sixteen and
> seven, until the next weekly release, which must attach the
> new light asset with the inclusion aggregates.
>
> **Version 0.16.0 (2027-01-01)** — release on GitHub, PyPI
> (`escola-da-minha-cidade-mcp`) and the official MCP server
> registry, with the `tamanho_das_turmas_cidade` tool (#15):
> distribution across schools of each school's mean students per
> class (median, percentiles, paired ratio and declared bands),
> by network and stage, always with a denominator, a shareable
> card of up to 700 characters and a question guide for families
> and the school council, with no ranking and no enrollment
> recommendation; the unit is the school, not each student's
> class, and classes are school totals, not per stage or shift.
> It answers from the light and the full database with the same
> numbers, with no new column; an older light asset declares the
> partiality and keeps the aggregate denominator. Sixteen tools
> in total and seven ready-made prompts, alongside the read-only
> public demonstration mode (#13), released in 0.15.0:
> code ready and tested, **no endpoint hosted and no cost
> contracted** — hosting requires a new decision, with provider,
> price and monthly cap approved beforehand (cap authorized at
> this stage: R$ 0/month). With `MCP_DEMONSTRACAO=1` on the HTTP
> transport, the endpoint needs no key, account or sign-up
> (incompatible with token, secret path and OAuth), read-only
> over the pre-provisioned light database — it refuses to start
> without it or over the full database, and no visitor call
> downloads a database or writes to disk —, with a limit of 30
> requests/minute per origin and a cap of 50,000 requests/month
> in the process itself (`429` with `Retry-After`; configurable,
> never unlimited), body up to 256 KiB, at most 100 sessions,
> `/health` open outside the caps declaring the mode, and a
> `demonstracao` field in every answer, with the limits and the
> path to the complete local installation, with no guaranteed
> availability and no star request; decision recorded in
> [docs/demonstracao.md](docs/demonstracao.md) (in Portuguese).
> The local/stdio mode stays free, complete and uncapped, with
> the sixteen tools and seven ready-made prompts, alongside the
> `escolas_sem_itens_essenciais_cidade` tool (#11): a citable
> list of schools in activity without essential
> items declared in the Census (library, labs, sports court,
> internet, broadband, drinking water, accessible bathroom and
> accessibility), by network and stage, always with a denominator
> — universe, declared, without the item and declaration coverage
> —, schools that declared not having the item kept separate from
> those with no declaration (missing declaration never becomes
> "does not have"), with no ranking and no enrollment
> recommendation, a shareable card and an accountability guide
> for the education office/council (source fact, source gap and
> document to ask for). It answers from the light database's
> per-school declared infrastructure and from the full one with
> the same numbers, with no new light-database column; an older
> light asset declares the partiality and keeps the aggregate
> denominator, naming no school — sixteen tools in total and seven
> ready-made prompts, alongside the schools that improved most,
> `escolas_que_avancaram_cidade` (#10: largest IDEB improvement
> between the two most recent published cycles, by stage and
> network, plus those that fell, ordered only by the change, with
> no quality ranking and no enrollment recommendation, explicit
> cycle years, coverage and denominator, and a question guide for
> the school council; the `escolas_busca` light directory is
> extended with each school's IDEB for the two most recent
> published cycles, and an older asset declares the partiality
> and computes no improvement from the aggregate), the
> family school comparison `comparar_escolas_da_familia` (#9:
> compare 2 to 5 schools by name, with city/state in each entry or
> the INEP code to disambiguate, a side-by-side table in the order
> given, with no ranking and no enrollment recommendation,
> practical questions for visiting each school and a shareable
> text card), the nationwide school name search
> `buscar_escola_por_nome` (#8) and the `pressao_por_vagas_cidade`
> tool (where the network is under the most pressure, by network
> and stage, without promising an open seat) and the
> `caminho_do_aluno_cidade` tool (where the student's path
> tightens when changing stage or network, compared with
> similar-sized cities), OAuth 2.1 as a *resource server* in HTTP
> mode (no charging: the local/stdio mode stays free and complete,
> with all sixteen tools), automatic download of the performance
> rates wired up and checked against the real 2025 edition file,
> the real School Census and IDEB validation recorded, the
> `rendimento_escolar_cidade` tool (approval, failure and dropout
> rates by network and stage, with a section in the city x-ray),
> Patreon support enabled, the optional protected HTTP mode, the
> installation and tested clients section and the Docker image on
> GHCR (`ghcr.io/gersonfreire/escola-da-minha-cidade-mcp`).
> The source validation spike is done
> ([docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md), in
> Portuguese) and the ingestion pipeline with the MVP tools, the
> city education x-ray, the city comparison and the IDEB evolution
> across cycles works over the local database. Install with
> `uvx escola-da-minha-cidade-mcp` (stdio transport); with no local
> database, the first query downloads the pre-aggregated light
> database (section below), and the full database remains
> available with `escola-da-minha-cidade-atualizar`. See
> [ROADMAP.md](ROADMAP.md).

If this project is useful to you, **please star the repository**:
https://github.com/gersonfreire/escola-da-minha-cidade-mcp — it is the
simplest signal that it is worth continuing.

## Support the maintenance on Patreon

Anyone who wants to support the maintenance with a monthly amount can do
so on Patreon: <https://www.patreon.com/gersonamorim>. Support is
voluntary and no feature depends on it: the server stays free and
complete for everyone, and the star above remains the immediate way to
help.

## What it answers

1. Which schools are in my city, by network and stage (daycare,
   preschool, elementary, high school)?
2. How is the IDEB of my city's municipal and state networks, and how has
   it evolved across cycles?
3. How many schools in the city have a library, labs, a sports court,
   internet and accessibility — with percentages and explicit
   denominators?
4. How many students, classes and teachers does school X have?
5. How is my city's education doing, in a single answer — school
   network, enrollments, teachers, IDEB and infrastructure?
6. How does my city's education compare with another city's, same year
   and cut, with size declared and no ranking?
7. How many students pass, fail and drop out in my city, by network and
   stage?
8. Where is my city's school network under the most pressure —
   students per class and per teacher, by network and stage, without
   promising an open seat?
9. Where does a student's path tighten in my city when moving between
   stages or networks, and how does that compare with similar-sized
   cities?
10. Where is the school with this name — without my knowing the city —
    and what is it like (network, stages, IDEB)?
11. I am choosing between two (or up to five) schools for my child:
    how do they compare side by side, with no ranking, and what
    should I ask on each visit?
12. Which schools in my city improved most in IDEB between the two
    most recent cycles — with what coverage, and what should the
    school council ask about that improvement?
13. Which schools in my city declared having no library, lab,
    sports court, internet or accessibility — out of how many that
    declared, and what do I ask the education office and council?
14. How large are the classes in my city — the median across
    schools, the bands and the difference by network and stage,
    with what denominator, and what do I ask the school and the
    council?

Tools: `escolas_da_cidade`, `ficha_da_escola`,
`buscar_escola_por_nome` (nationwide search by school name, without
needing to know the city: every term of the name present, accent- and
case-insensitive, only schools in activity in the most recent Census,
disambiguation by city/state/network and a simple record with network,
stages, declared enrollments, most recent published IDEB per stage and
municipality/network performance rates labeled as an aggregate; missing
data never becomes zero and ordering is by name similarity, never by
quality; answers from the light database
with the search directory and from the full one),
`comparar_escolas_da_familia` (compares 2 to 5 schools by name, with
city/state in each entry — `"Escola Municipal Alfa, Vitória/ES"` — or
the INEP code to disambiguate; an ambiguous name returns the
candidates and no school is picked alone. Side-by-side table in the
order given, with no ranking and no enrollment recommendation:
network, stages, enrollments, IDEB per stage with year and
municipality coverage, municipality/network performance rates
labeled as an aggregate, declared infrastructure, students per
class/teacher and network context, every indicator with year,
coverage and missing data — missing never becomes zero. Differences
against the first school only when comparable, with the refusal
declared. Ends with practical questions for visiting each school
(source fact, source gap and suggested question: library, labs,
accessibility, classes and seats, transport, meals and what the
source does not show) plus a shareable text card with years, limits
and links; answers from the light and the full database),
`escolas_que_avancaram_cidade` (schools with the largest IDEB
improvement between the two most recent published cycles in the
city, by stage and network, plus those that fell, ordered only by
the change, with no quality ranking and no enrollment
recommendation; explicit denominator — universe, comparable,
excluded and reason —, coverage with a declared threshold and an
alert below it, municipality/network performance rates labeled as
an aggregate, declared infrastructure and the network's movement
over the same period next to each school; a school without a
published IDEB in one of the cycles stays out and is counted,
absence never becomes zero or a fall; shareable card with city,
stage, cycles, coverage, source and links, and a question guide
for the school council and civil society to understand the
improvement, not just celebrate it; answers from the light
database with the extended directory and from the full one, and an
older light asset declares the partiality),
`escolas_sem_itens_essenciais_cidade` (a citable
list of schools in activity without essential items declared in
the most recent Census, per item of the declared list — library,
computer and science labs, sports court, internet, broadband,
drinking water, accessible bathroom and accessibility with some
listed resource —, by network and stage, with network/stage/item
filters; each item with universe, schools that declared,
with/without the item, no declaration, declaration coverage with
a declared threshold and the share without the item among those
that declared, plus network and stage breakdowns. Schools that
declared not having the item stay separate from those with no
declaration — missing declaration never becomes "does not have"
—, in neutral alphabetical order, with no quality ranking and no
enrollment recommendation; a shareable card with denominator,
limits, source and links, and an accountability guide for the
education office/council with source fact, source gap and
document to ask for; answers from the light and the full
database, and an older light asset declares the partiality
keeping the aggregate denominator, naming no school),
`tamanho_das_turmas_cidade` (distribution across schools in
activity of each school's mean students per class — total
enrollments / declared classes for the whole of basic
education —, with median, 25th/75th percentiles, paired ratio
and declared bands, by network and stage, with network/stage
filters; each cut with universe, schools in the calculation,
out of the calculation by reason and coverage with a declared
threshold. The unit is the school, not the size of each class
or of a student's class, and classes are school totals, not
per stage or shift: per stage it shows the overall mean of the
schools offering that stage, with no invented class size for
the stage; absence never becomes zero, with no ranking, no
enrollment recommendation and students per class is not an
open seat. Shareable card of up to 700 characters, question
guide for families and council, evolution across Census years
accumulated in the full database and Markdown/CSV export;
answers from the light and the full database with the same
numbers, and an older light asset declares the partiality
keeping the aggregate denominator),
`ideb_da_cidade`,
`infraestrutura_escolar`, `raio_x_educacao_cidade` (combined: schools
by network and stage, enrollments/teachers/classes, IDEB by stage and
network with school coverage, and infrastructure with explicit
denominators; a failing section comes back partial with its reason,
without taking the others down), `comparar_educacao_cidades` (2 to 5
cities in the same Census and IDEB year, in the order given and with
no ranking; differences against the first city only when both sides
have the value — missing data refuses the difference, with its
reason), `evolucao_ideb_cidade` (series by stage and network across
cycles, variation in points with the coverage of schools with a
published IDEB alongside; a cycle without disclosure refuses the
variation, never becomes zero), `rendimento_escolar_cidade` (approval,
failure and dropout rates in percent by network and stage, with year
and denominator declared — the denominator is enrollments with a
reported final status —, the non-response rate when the source carries
it, and a missing rate returned without its field, never as zero; the
matching section also joins the x-ray), `pressao_por_vagas_cidade`
(students per class and per teacher as a paired ratio, mean/median
school size, share above the city's median, enrollment concentration
and basic infrastructure of the most pressured group, by network and
stage in the same Census year, with explicit denominators and
between-network differences refused without a denominator; students
per class is not an open seat and classes/teachers are school totals,
not per stage) and `caminho_do_aluno_cidade` (enrollment funnel by
stage and network, schools offering each stage, raw and
duration-adjusted ratios between stages, continuity within the same
school and network, IDEB and performance rates with coverage, and a
comparison with similar-sized cities in the local database, with no
ranking; enrollment by stage is neither a tracked cohort nor an open
seat) and `cobertura_e_metodologia`, plus 7
ready-made prompts and the siblings' generic package wired in:
Markdown/CSV export (`formato`), a star request once per session, and
`cruzamento_sugerido` on answers mentioning a municipality. Tool names
and answers are in Portuguese, like the sibling projects.

## First query: light database

With no local database, the first query downloads **once** the light
database by municipality/network/stage — a release asset (about
16.5 MB in the 2025 edition published in 0.10.0; with the name-search
directory in 0.11.0, about 24.9 MB measured in the same edition,
versus about 840 MB for the full pipeline), with its SHA-256 checked
against the manifest — and caches it at `dados/escolas-leve.db`.
Municipality aggregates plus a light directory of schools in activity
in the most recent Census (name, city/state, network, stages,
enrollments, teachers, classes, declared infrastructure and IDEB
for the two most recent published cycles per stage) for name
search, the family school comparison, the schools that improved,
the schools without essential items and class size; no student
microdata. School summary by network/stage,
name search with the simple record, the family school comparison,
the schools that improved, the schools without essential items,
class size, IDEB, evolution, performance rates,
infrastructure, city x-ray and
city comparison answer from it with the same numbers as the full
database; the nominal city school list, the full school record,
seat-pressure and student-path tools require the full database, with
the refusal declared. An older light asset without the search
directory stays valid for city queries, and name search on it refuses
with instructions; an asset with the directory but older than the
school comparison answers the comparison declaring per-school
infrastructure and pressure unavailable in that database, estimating
nothing from the aggregate, and for essential items and class
size it keeps the aggregate denominator naming no school and
estimating no distribution; an asset older than the
schools that
improved, without each school's previous-cycle IDEB, declares the
partiality and computes no improvement from the aggregate. Every
answer
states in `fonte.base` which database answered and the data edition; a
download failure is a clear error with the manual path, never an
invented number. `ESCOLA_DA_MINHA_CIDADE_BASE_LEVE=0` turns the
automatic download off. Design, contents, integrity and release
process: [docs/base-leve.md](docs/base-leve.md) (in Portuguese).

## Building the full local database

There is no per-school query API and no key: data comes from INEP's
official annual files, downloaded once to your machine. The full
database, when present, takes precedence over the light one.

```bash
escola-da-minha-cidade-atualizar
```

It downloads the School Census, the six IDEB files and the school
performance rates by municipality of the latest edition (about 840 MB
combined in the 2025 edition, resumable if the connection drops),
validates each file's schema — a mismatch aborts the whole load, never
loads halfway — counts discards by reason and publishes the SQLite
database at `dados/escolas.db` atomically, preserving accumulated
years. Options include `--ano-rendimento` and
`--rendimento-arquivo` for an already downloaded rates file. The
rates download was checked against the real 2025 edition file
(32.9 MB, 5,571 municipalities, 76,605 records; the file carries no
non-response rate, and that absence is declared):
[docs/validacao-taxas-rendimento.md](docs/validacao-taxas-rendimento.md)
(in Portuguese). Without the full database, the first query uses the
light database (section above); with neither — download off or failed —
tools explain how to build one instead of inventing numbers. Point to
another database with `ESCOLA_DA_MINHA_CIDADE_BASE=/path/escolas.db`.
Only aggregates by school/municipality enter the database; student
microdata is never downloaded.

## Installation and clients

With no local database, the first query downloads the light database
(section above); for the full database, build it first and, in the configurations
below, replace `/path/to/escolas.db` with the path of the generated
database and make sure `uvx` is on the PATH the client sees. On first run
`uvx` downloads the package from PyPI; afterwards it uses the local cache.

### Compatibility

Clients actually tested by the project:

| Client | Transport | Version and test date | What was proven | Known limitations |
|---|---|---|---|---|
| Codex | stdio | codex-cli 0.164.0-alpha.9, 2026-12-26 | Recognized the `config.toml` configuration below (`codex mcp list`/`get`, server enabled) | No authenticated model session: a full conversation was not verified (see below) |

The query was checked on 2026-12-26 over the MCP protocol, with the same
command, arguments and variable as the configurations below: the server
(version 0.5.0, via `uvx`) listed the 8 tools and 3 prompts and answered
`cobertura_e_metodologia` with no local database generated, with the build
instruction and the `fonte` block, without inventing numbers. That proves
the server and the configuration; it does not prove a conversation inside
a client, which depends on each client's authenticated session, nor a
query over the real database, which requires downloading the INEP files.

Cursor and VS Code have ready-made configurations below, following the
sibling projects, but have **not been tested** in this project yet and so
are not in the table. If you use a client outside the table, report the
result in the issues: that is how a client gets into it, with a real
version and date.

**Codex (stdio, tested).** In `~/.codex/config.toml`:

```toml
[mcp_servers.escola-da-minha-cidade]
command = "uvx"
args = ["escola-da-minha-cidade-mcp"]
env = { ESCOLA_DA_MINHA_CIDADE_BASE = "/path/to/escolas.db" }
```

**Cursor (stdio, not tested).** In `~/.cursor/mcp.json` (all projects) or
`.cursor/mcp.json` (one project):

```json
{
  "mcpServers": {
    "escola-da-minha-cidade": {
      "command": "uvx",
      "args": ["escola-da-minha-cidade-mcp"],
      "env": { "ESCOLA_DA_MINHA_CIDADE_BASE": "/path/to/escolas.db" }
    }
  }
}
```

**VS Code (stdio, not tested).** Current VS Code reads the portable
`mcpServers` format from `~/.copilot/mcp-config.json` (all workspaces) or
`.mcp.json` at the project root (shareable with the team):

```json
{
  "mcpServers": {
    "escola-da-minha-cidade": {
      "type": "stdio",
      "command": "uvx",
      "args": ["escola-da-minha-cidade-mcp"],
      "env": { "ESCOLA_DA_MINHA_CIDADE_BASE": "/path/to/escolas.db" }
    }
  }
}
```

## Using Docker

Each release publishes an image to the GitHub Container Registry
(`ghcr.io/gersonfreire/escola-da-minha-cidade-mcp`, for amd64 and
arm64), so no Python install is needed. The image defaults
to stdio: the container runs with `-i`, with no published port;
protected HTTP is opt-in (section below).

The image **does not embed the schools database**: the database is
built on your machine from INEP open data (CC BY 4.0 under INEP
Ordinance no. 496/2021, with source attribution; see
[docs/validacao-real-inep.md](docs/validacao-real-inep.md), in
Portuguese). Build the database into a volume once, and mount the
same volume when starting the server:

```bash
# 1. Build (and, in later editions, update) the database in the volume
docker run --rm -v escola-da-minha-cidade-dados:/dados \
  ghcr.io/gersonfreire/escola-da-minha-cidade-mcp:latest \
  escola-da-minha-cidade-atualizar --destino /dados/escolas.db

# 2. MCP server over stdio, reading the database from the volume
docker run --rm -i -v escola-da-minha-cidade-dados:/dados \
  ghcr.io/gersonfreire/escola-da-minha-cidade-mcp:latest
```

The image already sets
`ESCOLA_DA_MINHA_CIDADE_BASE=/dados/escolas.db`, and the ZIPs
downloaded from INEP stay cached in the volume (`/dados/cache-inep`),
so the next update does not download everything again. If you mount a
host folder instead of the named volume
(`-v /path/to/data:/dados`), make sure the container user (uid 10001)
can write to it.

## Protected HTTP mode (optional)

The default remains stdio, for local clients. To expose the connector to
other people — for example, a custom connector speaking
`streamable-http` — run the same server over HTTP:

```bash
MCP_TRANSPORT=http escola-da-minha-cidade-mcp
# equivalent: escola-da-minha-cidade-mcp --transporte http
```

By default it listens only on `127.0.0.1:8000`, with the MCP endpoint at
`/mcp` and an open `GET /health` route (status, version and whether the
database is in place — never a path or a credential). All sixteen tools
answer exactly as over stdio, on the operator's local database, and they
are read-only: callers write nothing.

**Protection.** Outside the local machine (`MCP_HOST` other than
`127.0.0.1`), the server **refuses to start** without one of these
protections, unless explicitly waived
(`MCP_PERMITIR_SEM_AUTENTICACAO=1`, for operators who already protect it
another way, such as a private network):

- `MCP_TOKENS_POR_USUARIO`: one token per person, as
  `name=token,other=token`, required as `Authorization: Bearer <token>`.
  Each name identifies the caller inside the process (the star request
  counts per person) and revoking someone means removing their entry and
  restarting, without changing anyone else's token. At most 100 named
  tokens.
- `MCP_TOKEN`: one shared token, also as `Authorization: Bearer <token>`,
  for clients that allow custom headers. No per-person identity.
- `MCP_SEGREDO_URL`: secret path; the endpoint becomes `/mcp/<secret>`,
  for clients that cannot send their own authentication header. Treat
  the full URL as a password. Also no per-person identity.
- **OAuth 2.1** (`MCP_OAUTH_ISSUER` + `MCP_OAUTH_RESOURCE`): if you
  already run an authorization server (identity provider), this server
  acts as a *resource server*: it validates the JWT access token sent
  as `Authorization: Bearer <token>` against the issuer's JWKS
  (discovered from its metadata, or set with `MCP_OAUTH_JWKS_URL`) and
  publishes protected-resource metadata (RFC 9728) at
  `/.well-known/oauth-protected-resource`, so clients can discover
  where to authenticate. `MCP_OAUTH_RESOURCE` is the endpoint's
  canonical public URL and the audience required in the token;
  `MCP_OAUTH_SCOPES` can require scopes on every token. There is no
  authorization server, no accounts and no charging here: OAuth is
  authentication only, whoever gets in calls the same sixteen tools, and
  local/stdio mode stays free and complete, with no OAuth at all.

Token and secret path can be combined; then both are required. OAuth
coexists with the static tokens: any valid credential gets in, so you
can migrate without cutting off token users. Each value
must be at least 16 characters, but for public use generate at least 32
random bytes — `python -c "import secrets; print(secrets.token_urlsafe(32))"`
— shorter values warn at startup. With a secret path, the process access
log is turned off so the secret does not land in logs. The source (INEP)
still needs no key or registration: the token protects the operator's
server, it is not a source credential.

**Declared limits:** at most 1,000 HTTP sessions, 30 minutes of session
idle time, MCP request bodies up to 4 MiB and 100 named tokens. There is
no rate limit and no per-person quota in this protected mode (the public
demo below has both, in-process), and no built-in authorization server
(OAuth validates tokens from an external issuer; opaque tokens, with no
verifiable signature, are not accepted): whoever exposes the server
publicly terminates HTTPS in a trusted proxy, applies rate
limiting and alerts there, and sets `MCP_ALLOWED_HOSTS` to the public
domain (Host/Origin validation against DNS rebinding). Details and the
incident-response plan are in
[docs/seguranca-http.md](docs/seguranca-http.md) (in Portuguese). It has
not yet been tested in a full conversation inside a real HTTP client;
verification is by offline tests over the ASGI app (`tests/test_http.py`).

With Docker, HTTP is opt-in on the same image (the image default remains
stdio): publish the port, listen on `0.0.0.0` inside the container and set
the protection:

```bash
docker run -d -p 8000:8000 -v escola-da-minha-cidade-dados:/dados \
  -e MCP_TRANSPORT=http -e MCP_HOST=0.0.0.0 \
  -e MCP_TOKENS_POR_USUARIO="ana=<long-random-token>" \
  ghcr.io/gersonfreire/escola-da-minha-cidade-mcp:latest
curl http://127.0.0.1:8000/health
```

Environment variables for HTTP mode: `MCP_TRANSPORT` (`stdio` default, or
`http`), `MCP_HOST` (default `127.0.0.1`), `PORT` or `MCP_PORT` (default
8000), `MCP_HTTP_PATH` (default `/mcp`), `MCP_TOKENS_POR_USUARIO`,
`MCP_TOKEN`, `MCP_SEGREDO_URL`, `MCP_OAUTH_ISSUER`,
`MCP_OAUTH_RESOURCE`, `MCP_OAUTH_JWKS_URL`, `MCP_OAUTH_SCOPES`,
`MCP_OAUTH_ALGORITHMS`, `MCP_ALLOWED_HOSTS`,
`MCP_PERMITIR_SEM_AUTENTICACAO` and the demo ones below.

### Public read-only demo (code ready, nothing hosted)

Decision recorded in [docs/demonstracao.md](docs/demonstracao.md)
(in Portuguese, #13): the demo mode exists and is tested, but **no
endpoint is hosted and no cost has been contracted** — hosting
requires a new decision, with provider, price and monthly cap
approved beforehand. There is no public URL to paste today; the
first experience remains the local install (free and complete) with
the light database downloaded on first query.

For whoever operates the demo one day, it is deliberately smaller
than local mode: `MCP_DEMONSTRACAO=1` with `MCP_TRANSPORT=http`, no
key, account or registration (incompatible with token, secret path
and OAuth), read-only over the pre-provisioned light database — it
refuses to start without it or over the full database, and no
visitor call downloads a database or writes to disk — with a limit
of 30 requests/minute per origin and a cap of 50,000
requests/month in-process (`429` with `Retry-After` beyond that;
configurable via `MCP_DEMONSTRACAO_LIMITE_POR_MINUTO` and
`MCP_DEMONSTRACAO_TETO_MENSAL`, never unlimited), bodies up to
256 KiB, at most 100 sessions, `/health` open outside the caps and
no personal data stored. Tools that need the full database declare
the partiality, and every answer carries a `demonstracao` field
with the limits and the path to the complete local install, with
no availability promised.

## Limitations stated from day one

- **ENEM is out of the MVP.** INEP has not computed or published ENEM
  results by school since the 2015 edition, and there is no official
  aggregate file by school or municipality. School averages computed by
  third parties from participant microdata are not official disclosure —
  and student microdata never enters this project. If official aggregate
  disclosure ever returns, the tool comes back as a roadmap item with its
  own validation.
- **Annual/biennial data.** The School Census and the performance
  rates are annual; IDEB is biennial. Every answer states the data
  year; no pretending it is real-time.
- **Performance-rate denominator.** Approval, failure and dropout add
  up to 100% of enrollments with a reported final status (approved +
  failed + dropout); enrollments without a reported status stay out
  of the denominator and show up in the non-response rate when the
  spreadsheet carries it. Youth/adult education (EJA) and special
  classes are outside the source's calculation, and a missing rate
  (`--`) never becomes zero.
- **No unfair rankings.** IDEB reflects socioeconomic context,
  selectivity and participation, not only the school. The product does
  not rank schools by "quality" or produce "best schools" lists; every
  indicator carries its limiting context, and a school with no published
  IDEB is reported as such — never as zero.
- **No address, neighborhood or postal code** in the 2025 Census school
  table: neighborhood filters and "near me" are not feasible with this
  source.
- **Aggregates by school/municipality only.** No student-level data is
  ingested or redistributed. Raw data stays out of the repository and
  the project publishes no derived database; INEP open data is under
  CC BY 4.0 (INEP Ordinance no. 496/2021), with source attribution in
  every answer
  ([docs/validacao-real-inep.md](docs/validacao-real-inep.md), in
  Portuguese).
- **A suspended/closed school is not an open school.** Queries filter by
  operating status and declare the filter.

## Source

Official annual INEP files, free and keyless: School Census microdata
(tables aggregated by school), IDEB results by school and municipality
and the School Performance Rates spreadsheet by municipality. There is no per-school query API: like the sibling project
Preço na Bomba, the design is an ingestion pipeline plus a local SQLite
database, with schema validation on every load — a mismatch aborts the
whole load, never loads halfway. Spike measurements: 2025 Census with
214,192 schools across 5,571 municipalities; IDEB with the full
historical series in a single file (elementary stages since 2005, high
school since 2017). Details in
[docs/validacao-fonte-inep.md](docs/validacao-fonte-inep.md).

## Where this project is listed

- **Project page:** https://gersonfreire.github.io/ — showcase of the four open-data MCP servers
- **Official MCP server registry:** `io.github.gersonfreire/escola-da-minha-cidade-mcp` (current published version)
- **Glama:** grade A in the directory's evaluation — https://glama.ai/mcp/servers/gersonfreire/escola-da-minha-cidade-mcp
- **LightNow:** https://lightnow.ai/servers/io.github.gersonfreire/escola-da-minha-cidade-mcp

Downloads and clones include automation from directories and installers;
they are not a user count.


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
