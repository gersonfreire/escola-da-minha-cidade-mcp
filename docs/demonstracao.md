# Endpoint hospedado de demonstração: decisão e modo de operação

Registro da decisão da issue #13, em 31/12/2026. Este documento é a
decisão; o código do modo demonstração existe e é testado, mas
**nenhum endpoint está hospedado e nenhum custo foi contratado**.
Sem decisão nova de quem mantém o projeto, nada é hospedado.

## Decisão

Preparar o código e **não hospedar agora**.

- **Custo atual: R$ 0.** Nenhum provedor foi contratado, nenhuma
  conta foi criada e nenhum plano foi assinado para esta frente.
- **Teto financeiro autorizado nesta etapa: R$ 0/mês.** Hospedar
  depois exige decisão nova e explícita de quem mantém, com
  provedor, valor cotado e teto mensal em reais registrados antes
  de qualquer contrato. Este documento não autoriza gasto nenhum.
- **Teto operacional já imposto pelo código** (vale para qualquer
  hospedagem futura, e é o freio enquanto não há teto financeiro
  aprovado): no máximo **30 requisições por minuto por origem** e
  **50.000 requisições por mês** no total, por padrão. Ao atingir o
  teto mensal, o endpoint responde `429` até o mês seguinte em vez
  de continuar consumindo; ao atingir o limite por origem, responde
  `429` com `Retry-After`. Os dois valores são configuráveis por
  quem opera, mas nunca zero nem ilimitados: configuração inválida
  recusa a inicialização.
- **Operação estimada, se um dia hospedar:** um único processo
  pequeno (a mesma imagem/processo do modo HTTP), sobre a base leve
  pré-provisionada (asset de cerca de 26 MB, o mesmo das releases),
  sem chave da fonte (o INEP é dado aberto), sem banco de contas,
  sem fila e sem escrita de quem chama. A manutenção acompanha o
  ritmo já existente do projeto: atualizar a base leve junto da
  release semanal e olhar o healthcheck. Não há estimativa de
  preço de provedor neste registro porque nenhum provedor foi
  escolhido nem cotado; inventar um valor aqui seria fingir uma
  decisão que não foi tomada.
- **Desligamento simples, a qualquer momento:** parar o serviço ou
  retirar `MCP_DEMONSTRACAO=1` do ambiente e reiniciar. Não há
  conta de visitante para encerrar, dado de visitante para apagar
  nem compromisso de disponibilidade para honrar. Critérios para
  desligar ou nem ligar: custo acima do teto aprovado, abuso que
  os limites não contenham, manutenção virando carga recorrente, ou
  a medição abaixo não mostrar ganho de primeira experiência.

## O que o modo demonstração faz (código pronto)

Ligado com `MCP_DEMONSTRACAO=1` junto do transporte HTTP
(`MCP_TRANSPORT=http`). No stdio ele é recusado: o modo local
continua gratuito, completo e sem tetos, e é o caminho recomendado
para uso de verdade.

- **Sem chave, conta ou cadastro** para quem experimenta — e, por
  isso, incompatível com token, caminho secreto e OAuth. Ou o
  endpoint é demonstração pública com tetos, ou é o modo HTTP
  protegido para pessoas conhecidas; a combinação é recusada na
  inicialização. O OAuth 2.1 resource server existente continua
  valendo para o modo protegido, sem contas nem cobrança próprias.
- **Somente leitura.** As dezesseis ferramentas já são de leitura e a
  base é aberta com `mode=ro`. Além disso, a demonstração exige a
  **base leve pré-provisionada** por quem opera (asset da release,
  apontado por `ESCOLA_DA_MINHA_CIDADE_BASE` ou já em cache válido)
  e recusa iniciar sem ela ou sobre a base completa. Nenhuma
  chamada de visitante baixa base, escreve em disco ou dispara o
  pipeline: o download automático da base leve é desligado no
  processo da demonstração. Montar o arquivo somente leitura é o
  arranjo recomendado.
- **Parcialidade declarada.** A demonstração roda sobre a base
  leve; ferramenta que exige a base completa (ficha completa,
  pressão por vagas, caminho do aluno) declara a parcialidade na
  resposta, como já faz hoje na base leve. Toda resposta em modo
  demonstração traz o campo `demonstracao` com os limites, a base
  leve e o caminho para a instalação local completa. Não há dado
  individual de aluno em base nenhuma deste projeto.
- **Limite de taxa por origem e teto mensal** no próprio processo
  (`src/escola_da_minha_cidade_mcp/demonstracao.py`), com `429`,
  `Retry-After` e mensagem que aponta a instalação local. Corpo de
  requisição de até 256 KiB e no máximo 100 sessões neste modo
  (contra 4 MiB e 1.000 no modo protegido). Os contadores vivem em
  memória: reiniciar zera a janela e o mês em curso — limite
  conhecido e declarado, não contabilidade.
- **Sem dado pessoal.** A origem entra só como resumo (sha256) em
  memória, para contar a janela de um minuto; nada é gravado. O
  processo não emite log de acesso neste modo. Logs de proxy ou da
  plataforma, se existirem, são responsabilidade de quem opera —
  e o arranjo recomendado é não reter endereço de visitante.
- **Healthcheck** aberto em `GET /health` (status, versão, base no
  lugar e `demonstracao: true`), fora do limite de taxa e do teto
  mensal, sem caminho, credencial ou dado de visitante.
- **Sem pedido de estrela dentro da demonstração:** sem identidade,
  a contagem seria global. O convite fica na página e no README,
  onde a demonstração for anunciada — se um dia for.

### Variáveis

| Variável | Padrão | O que faz |
|---|---|---|
| `MCP_DEMONSTRACAO` | desligado | `1` liga o modo (só com `MCP_TRANSPORT=http`) |
| `MCP_DEMONSTRACAO_LIMITE_POR_MINUTO` | `30` | requisições/minuto por origem (1–10.000) |
| `MCP_DEMONSTRACAO_TETO_MENSAL` | `50000` | requisições/mês no total (1–10.000.000) |
| `MCP_DEMONSTRACAO_CONFIAR_PROXY` | desligado | `1` usa o primeiro `X-Forwarded-For` como origem; só atrás de proxy que sobrescreve o cabeçalho |

Exemplo de subida (sem segredo nenhum para guardar):

```bash
MCP_TRANSPORT=http MCP_HOST=0.0.0.0 \
MCP_DEMONSTRACAO=1 \
MCP_ALLOWED_HOSTS="mcp.exemplo.com.br" \
ESCOLA_DA_MINHA_CIDADE_BASE="/dados/escolas-leve.db" \
escola-da-minha-cidade-mcp
curl http://127.0.0.1:8000/health
```

Quem hospedar termina HTTPS num proxy confiável, define
`MCP_ALLOWED_HOSTS` com o domínio público e só liga
`MCP_DEMONSTRACAO_CONFIAR_PROXY=1` se esse proxy sobrescrever o
`X-Forwarded-For`; sem isso, quem chama forjaria a própria origem
e escaparia do limite por minuto (o teto mensal global vale de
qualquer forma). Sem proxy, todas as origens atrás dele contam
como uma só — o limite fica mais apertado, nunca mais frouxo.

## Medição honesta, se um dia hospedar

Comparar as 4 semanas após a entrada no ar com a média anterior:
visitas únicas da vitrine, estrelas e instalações — os indicadores
que o projeto já acompanha. Requisição ao endpoint **não é pessoa**
e nunca deve ser apresentada como usuário: cliente MCP faz várias
chamadas por conversa, e automação também chama. Se a primeira
experiência não melhorar nesses indicadores, o critério de
desligamento acima se aplica e a demonstração sai do ar sem drama.

## Fora desta frente

- **Portal da Transparência:** fora, por decisão registrada na
  issue. Aquele projeto exige a chave de API de cada usuário;
  hospedar uma chave própria mudaria o modelo (custo, abuso e
  responsabilidade pela chave de terceiros). Não reabrir sem
  decisão nova.
- Cobrança, contas próprias, ferramenta paga, promessa de
  disponibilidade e substituir a instalação local: fora de escopo,
  como na issue. A demonstração é vitrine com teto; o produto
  completo continua sendo o modo local/stdio gratuito.

## Verificação

`tests/test_demonstracao.py`, sem internet: configuração padrão e
inválida, limite por origem com `Retry-After`, teto mensal global,
`/health` fora dos tetos declarando o modo, virada de janela e de
mês com relógio falso, origem atrás de proxy só com confiança
explícita, incompatibilidade com token/caminho secreto, base só
leve e pré-provisionada, aviso `demonstracao` nas respostas sem
pedido de estrela, e recusa de subir em stdio ou sem base leve.
Não foi testado num cliente HTTP de verdade nem em hospedagem real
— porque nada foi hospedado.
