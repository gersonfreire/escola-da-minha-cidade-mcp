# Política de segurança

## Versões com suporte

| Versão | Suporte |
| ------ | ------- |
| 0.8.x  | Sim     |
| < 0.8  | Não     |

## Como relatar uma vulnerabilidade

Não abra issue pública para falhas de segurança.

Use o relato privado do GitHub: na aba **Security** do repositório, clique em
**Report a vulnerability**. Descreva o problema, como reproduzi-lo e o impacto possível.

A resposta inicial deve vir em até 7 dias. Se a falha for confirmada, a correção sai em uma nova
versão e o relato é creditado a quem o enviou, se essa pessoa quiser.

## Credenciais

Este servidor não pede chave nem cadastro: a fonte são os arquivos públicos
do INEP. No modo HTTP opcional, quem opera pode exigir token de quem chama
(`MCP_TOKENS_POR_USUARIO`, `MCP_TOKEN`, `MCP_SEGREDO_URL` e/ou OAuth
com emissor externo, `MCP_OAUTH_ISSUER` + `MCP_OAUTH_RESOURCE`); isso protege
o servidor de quem opera, não é credencial da fonte — veja
[docs/seguranca-http.md](docs/seguranca-http.md). Nunca inclua credenciais em
código, issues, pull requests ou logs deste repositório.

## Escopo

Este projeto apenas lê os arquivos públicos do Censo Escolar e do IDEB
publicados pelo INEP, em agregados por escola/município. Problemas nos
próprios arquivos ou no site do INEP devem ser relatados ao INEP, não aqui.
Projeto independente e não oficial, sem vínculo com o INEP.
