# Segurança do modo HTTP

Documento do modo HTTP protegido, publicado na 0.6.0 e atualizado com o
OAuth 2.1 como resource server na 0.8.0. Descreve as
proteções existentes, os limites conhecidos do desenho e o plano de
resposta a incidentes para quem opera o servidor.
É uma revisão do próprio projeto, **não uma auditoria de segurança
independente**, no mesmo padrão do projeto irmão
[mcp-portal-transparencia](https://github.com/gersonfreire/mcp-portal-transparencia).

O transporte padrão continua stdio, para clientes locais na mesma máquina.
O HTTP é opcional (`MCP_TRANSPORT=http` ou `--transporte http`) e serve
para expor o conector a outras pessoas sobre a base local de quem opera.
A fonte (INEP) continua sem chave nem cadastro: a credencial protege o servidor
de quem opera, não é credencial da fonte. As dezesseis ferramentas são só de
leitura sobre a base local de quem opera: quem chama não escreve nada.

O servidor não implementa servidor de autorização, contas nem cobrança.
A exceção deliberada à proteção é o modo demonstração
(`MCP_DEMONSTRACAO=1`, decisão em
[demonstracao.md](demonstracao.md)): endpoint público sem chave,
somente leitura sobre a base leve pré-provisionada, com limite de
taxa por origem e teto mensal de requisições no próprio processo.
Nenhum endpoint de demonstração está hospedado nem custo foi
contratado; o código existe para a decisão de hospedar, se um dia
for tomada, já nascer com os tetos. Demonstração não combina com
token, caminho secreto nem OAuth — a combinação é recusada na
inicialização.
No modo HTTP, o acesso é protegido por token por usuário, por token
compartilhado, por caminho secreto, por combinação de token com caminho
secreto ou por OAuth 2.1 com um servidor de autorização externo: este
servidor atua como *resource server* e valida o access token JWT de quem
chama. OAuth aqui é só autenticação — quem entra, por qualquer meio,
chama as mesmas dezesseis ferramentas, sem plano pago nem ferramenta
reservada, e o modo local/stdio continua gratuito e completo, sem OAuth
nenhum.

## Superfícies revisadas

### Token por usuário, token compartilhado, caminho secreto e OAuth

- Fora da máquina local, o servidor se recusa a iniciar sem
  `MCP_TOKENS_POR_USUARIO`, `MCP_TOKEN`, `MCP_SEGREDO_URL` ou OAuth
  (`MCP_OAUTH_ISSUER` + `MCP_OAUTH_RESOURCE`), salvo se
  quem opera definir explicitamente `MCP_PERMITIR_SEM_AUTENTICACAO=1`
  por já ter outra proteção na frente. Nesse caso, quem souber a URL
  consulta a base local de quem opera.
- `MCP_TOKENS_POR_USUARIO` aceita um token por pessoa, no formato
  `nome=token,outra=token` (no máximo 100), exigido como
  `Authorization: Bearer <token>`. O nome identifica quem chamou dentro
  do processo: o pedido de estrela conta por pessoa. Revogar uma pessoa
  é tirar a entrada dela e reiniciar, sem trocar o token das outras.
  Nome repetido, token repetido ou nome com caractere fora de letras,
  números, `.`, `-` e `_` são recusados na inicialização.
- `MCP_TOKEN` é um token compartilhado, também como
  `Authorization: Bearer <token>`. Não há identidade: a contagem do
  pedido de estrela é compartilhada entre quem usa o token.
- `MCP_SEGREDO_URL` muda o endpoint para `/mcp/<segredo>` (ou o caminho
  base configurado mais o segredo), para clientes que não enviam
  cabeçalho de autenticação próprio. O caminho comum responde 404. Também
  não há identidade por pessoa. Token e caminho secreto podem ser usados
  juntos; nesse caso, os dois são exigidos.
- **OAuth 2.1 (resource server).** Com `MCP_OAUTH_ISSUER` (emissor do
  servidor de autorização) e `MCP_OAUTH_RESOURCE` (URL pública canônica
  deste endpoint) definidos juntos — um sem o outro é erro de
  configuração —, o servidor aceita access token JWT como
  `Authorization: Bearer <token>` e publica os metadados do recurso
  protegido (RFC 9728) em `/.well-known/oauth-protected-resource` (e na
  variante com o caminho do recurso), abertos, com o emissor e os
  escopos exigidos. A resposta 401 aponta esses metadados no cabeçalho
  `WWW-Authenticate`, como pede a especificação de autorização do MCP.
  A validação confere: assinatura contra o JWKS do emissor (descoberto
  nos metadados dele — RFC 8414 e depois OpenID Connect Discovery — ou
  em `MCP_OAUTH_JWKS_URL`; cache de 5 minutos, nova busca diante de
  `kid` desconhecido para acompanhar rotação de chave, com intervalo
  mínimo entre buscas forçadas), `iss` igual ao emissor configurado,
  `aud` contendo o recurso configurado (token emitido para outro
  recurso é recusado), `exp` obrigatório, `nbf`/`iat` quando presentes
  (tolerância de relógio de 60 segundos), `sub` obrigatório e os
  escopos de `MCP_OAUTH_SCOPES`, quando definidos (claims `scope` ou
  `scp`; token válido sem os escopos recebe 403
  `insufficient_scope`). Só algoritmos assimétricos são aceitos
  (`RS256` e `ES256` por padrão, ajustável em `MCP_OAUTH_ALGORITHMS`
  dentro de uma lista permitida; `none` e HMAC são sempre recusados) e
  o token tem teto de 16 KiB. Emissor, recurso e JWKS precisam ser
  https fora da máquina local, e a busca ao emissor tem timeout de 5
  segundos, teto de 1 MiB e redirecionamento só para https. A
  identidade interna é um resumo (sha256) de emissor+`sub`, para a
  contagem do pedido de estrela por pessoa sem guardar o `sub`. OAuth
  convive com os tokens estáticos: qualquer credencial válida entra.
  Revogar uma pessoa é no servidor de autorização (desativar a conta ou
  encurtar a validade do token); aqui, trocar o emissor ou o recurso e
  reiniciar invalida os tokens anteriores. Limites declarados: token
  opaco não é aceito (sem introspecção, RFC 7662), não há registro
  dinâmico de clientes nem fluxo de autorização neste servidor — isso é
  do servidor de autorização — e ainda não foi testado contra um
  provedor de identidade real nem numa conversa completa de cliente MCP
  com OAuth; a verificação é por testes sem internet com chaves geradas
  no próprio teste (`tests/test_oauth.py`).
- A comparação de token usa `hmac.compare_digest`, contra todos os
  tokens configurados, sem parar no primeiro acerto. A resposta 401 não
  mostra token nenhum, não guarda cache e não detalha se o problema foi
  ausência, esquema ou valor do cabeçalho.
- Valores com menos de 16 caracteres são recusados. Valores entre 16 e
  31 caracteres são aceitos com aviso na inicialização. Para uso
  público, gere pelo menos 32 bytes aleatórios, por exemplo com
  `python -c "import secrets; print(secrets.token_urlsafe(32))"`, e não
  use palavra, nome do projeto ou valor reaproveitado de outro serviço.
- Não há papéis nem permissões por ferramenta: quem entra pode chamar as
  dezesseis ferramentas, todas de leitura sobre a base local de quem opera.
  Escopo OAuth, quando exigido, vale para o servidor inteiro, não por
  ferramenta, e não é plano pago.
  Não há período de sobreposição na rotação: trocar um valor e reiniciar
  invalida o antigo na hora.
- No modo protegido, o aplicativo não limita tentativas de
  autenticação nem de adivinhação do caminho. A entropia do valor
  gerado é a proteção principal; quem opera um servidor protegido
  público deve aplicar limite de taxa e alertas no proxy ou na
  plataforma. Não registre o cabeçalho `Authorization` nem a URL
  completa com o segredo nos logs do proxy. Na demonstração, que
  não tem credencial para adivinhar, o limite de taxa por origem
  (30/minuto por padrão) e o teto mensal (50.000/mês por padrão)
  são do próprio processo, com `429` e `Retry-After`; os
  contadores vivem em memória e reiniciar zera janela e mês.
- O processo serve HTTP. Em produção, termine HTTPS num proxy confiável
  e impeça acesso direto à porta do aplicativo; sem isso, token e
  caminho secreto podem ser observados no caminho.

Verificação: `tests/test_http.py` cobre token ausente e errado, token por
usuário com contagem do pedido de estrela separada, caminho secreto, uso
cumulativo dos dois, recusa de exposição sem proteção, valores curtos ou
inválidos e avisos de configuração. `tests/test_oauth.py` cobre token
JWT válido (RSA e EC), expirado, emissor/audiência errados, assinatura
de outra chave, `kid` desconhecido, algoritmos simétricos e `none`
recusados, escopo faltante (403), rotação de chave, falha de busca com
cache, descoberta pelos metadados do emissor, configuração inválida,
metadados do recurso protegido e convivência com token estático.

### Host, Origin e DNS rebinding

Com `MCP_ALLOWED_HOSTS` definido, o SDK valida os cabeçalhos `Host` e
`Origin` do endpoint MCP contra os domínios informados e também aceita a
origem `https://claude.ai`. Em `127.0.0.1`, `localhost` ou `::1`, o SDK
ativa a proteção local padrão. Fora da máquina local e sem
`MCP_ALLOWED_HOSTS`, o servidor avisa na inicialização que essa validação
não está ativa; nesse caso, ela precisa ser feita pelo proxy.

Essa proteção não substitui token, caminho secreto nem HTTPS. Ela reduz o
risco de um site ou nome inesperado alcançar o endpoint, mas não
identifica usuários.

### Limites declarados

- No máximo 1.000 sessões HTTP e 30 minutos de ociosidade por sessão
  (100 sessões na demonstração).
- Corpo de requisição MCP de até 4 MiB (256 KiB na demonstração).
- No máximo 100 tokens nomeados em `MCP_TOKENS_POR_USUARIO`.
- O app é stateless e responde JSON: cada requisição se basta e a
  identidade, quando há token nomeado, vem do cabeçalho de cada chamada.
  Reiniciar o processo zera a contagem do pedido de estrela.
- No modo protegido, não há limite de taxa, cota por pessoa ou por
  endereço. Abuso por quem já tem acesso pode consumir CPU de quem
  opera; limite de taxa e cotas pertencem ao proxy quando o servidor
  protegido é público. Na demonstração há limite por origem e teto
  mensal no processo (acima), e a origem só entra como resumo
  (sha256) em memória; `X-Forwarded-For` só é aceito como origem
  com `MCP_DEMONSTRACAO_CONFIAR_PROXY=1`, atrás de proxy que
  sobrescreve o cabeçalho — sem isso ele é ignorado, para ninguém
  forjar a própria origem.

### Rota `/health`

`GET /health` fica aberta mesmo com token e caminho secreto, para
plataformas de deploy poderem verificar o processo. Ela devolve somente
status, versão, se a base de escolas está no lugar e se o processo
está em modo demonstração — nunca caminho, token, segredo, nome de
usuário ou sessão. A resposta leva `Cache-Control: no-store` e
`X-Content-Type-Options: nosniff`. Na demonstração, ela fica fora
do limite de taxa e do teto mensal.

Mesmo assim, ela revela a versão e se há base a quem alcançar o servidor.
Se isso não for aceitável no seu ambiente, restrinja `/health` no proxy à
rede da plataforma de monitoramento.

Verificação: `tests/test_http.py` confere a rota aberta com as proteções
ligadas e a ausência dos segredos na resposta.

### Logs e mensagens de erro

- O log de acesso do Uvicorn fica desligado quando há caminho secreto,
  para a URL com segredo não ir ao log do processo, e na
  demonstração, para endereço de visitante não virar registro. Com
  somente token, o log de acesso pode ficar ligado; ele não deve
  registrar o cabeçalho `Authorization`.
- No modo HTTP, um filtro mascara nos logs do SDK e do servidor valores
  de `Authorization`, `mcp-session-id` e identificadores em formato
  UUID, inclusive em texto de exceção. O aviso de inicialização mascara
  o caminho secreto e mostra só a quantidade de tokens nomeados, nunca
  nomes nem valores. Isso não alcança logs de proxy, plataforma ou
  cliente.
- O projeto não mantém trilha de auditoria de quem chamou cada
  ferramenta. Isso reduz exposição de dados, mas limita a investigação:
  sem logs do proxy, o operador pode não conseguir saber quem usou o
  servidor, quantas chamadas fez ou quais consultas foram feitas.

## O que não existe

- Servidor de autorização próprio, contas, cobrança, papéis ou
  permissões por ferramenta. O OAuth valida tokens de um emissor
  externo; emissão, cadastro e revogação de pessoas são dele.
- Introspecção de token opaco (RFC 7662) e teste contra um provedor de
  identidade real ou cliente MCP com fluxo OAuth completo.
- Auditoria de segurança independente.
- Garantia de disponibilidade ou de identificação do autor de uma
  chamada além do nome do token nomeado, dentro do processo. Limite
  de abuso por pessoa só existe na demonstração, por origem e com
  teto mensal, em memória; no modo protegido ele é do proxy.
- Endpoint de demonstração hospedado: decisão registrada de não
  hospedar nem contratar custo agora (demonstracao.md). O modo
  existe no código, desligado por padrão.
- Teste numa conversa completa dentro de um cliente HTTP de verdade: o
  modo HTTP foi verificado por testes sem internet sobre o app ASGI, não
  num cliente com sessão autenticada.
- Proteção contra quem já conhece um token ou o caminho secreto, além da
  revogação e dos limites descritos acima.

## Plano de resposta a incidentes

Este plano é para quem opera um servidor público ou compartilhado. Ele
assume acesso ao painel ou ambiente onde as variáveis são definidas e
capacidade de reiniciar o processo. Não cole segredos em issue, chat,
captura de tela ou registro do incidente.

### Primeiros passos, em qualquer suspeita

1. **Contenha.** Se houver uso indevido em andamento, retire o servidor
   do ar no proxy ou restrinja o acesso à sua rede. Não espere
   identificar o autor antes de conter. Na demonstração, conter é
   parar o serviço ou retirar `MCP_DEMONSTRACAO=1` e reiniciar:
   não há conta nem dado de visitante para preservar.
2. **Preserve o mínimo de evidência.** Guarde horário, sinais
   observados, versão, contagens e trechos de log já mascarados. Não
   copie token, segredo ou identificador de sessão para o registro.
3. **Rotacione o acesso.** Com OAuth, revogue no servidor de
   autorização (conta ou sessões da pessoa); tokens já emitidos valem
   até expirar, então encurte a validade ou, em incidente grave, troque
   `MCP_OAUTH_ISSUER`/`MCP_OAUTH_RESOURCE` e reinicie. Com token por
   usuário, tire a entrada da pessoa suspeita (ou troque só o token dela) e reinicie; as outras não
   são afetadas. Com token compartilhado ou caminho secreto, gere
   valores novos, atualize o ambiente e reinicie: o valor antigo deixa
   de valer imediatamente, sem período de sobreposição. Atualize os
   clientes legítimos pelo canal já usado para distribuir a
   configuração.
4. **Confira a base.** As ferramentas são só de leitura, então quem
   chamou não alterou a base local; o risco é de consulta indevida, não
   de escrita. Confira mesmo assim que a base e o ambiente não foram
   tocados por outra via.
5. **Verifique.** Confira `/health`, uma chamada legítima com a
   configuração nova e a recusa com a configuração antiga. Observe erros
   401/404 e volume no proxy sem registrar segredos.
6. **Avise os usuários.** Diga o que foi trocado e o que cada pessoa
   precisa atualizar. Não afirme que "nada foi acessado" se os logs
   disponíveis não permitem provar isso.
7. **Registre e corrija.** Anote linha do tempo, impacto conhecido,
   impacto desconhecido, ações, comunicações e a mudança que evita
   repetição. Falha de segurança do projeto deve ser relatada pelo canal
   privado descrito em [SECURITY.md](../SECURITY.md), não em issue
   pública.

### Token ou caminho secreto vazado

Trate qualquer pessoa que viu o valor como autorizada até a rotação.
Gere um valor novo com pelo menos 32 bytes aleatórios, atualize o
ambiente, reinicie e redistribua somente para quem deve usar. Se token e
caminho secreto estiverem ativos e não der para saber qual vazou, troque
os dois. Revise onde o valor antigo pode ter ficado: histórico de
conversa, configuração do cliente, logs do proxy, capturas de tela,
arquivos `.env` e backups. Apagar a cópia visível não substitui a
rotação.
