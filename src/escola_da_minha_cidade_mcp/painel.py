"""Painel visual interativo (MCP App) da cidade: raio-x, itens essenciais e inclusão.

Padrão da extensão MCP Apps (``io.modelcontextprotocol/ui``, especificação
2026-01-26), replicando o painel do Preço na Bomba: as ferramentas
``raio_x_educacao_cidade``, ``escolas_sem_itens_essenciais_cidade`` e
``inclusao_educacao_especial_cidade`` declaram ``_meta.ui.resourceUri``
apontando para o recurso ``ui://`` deste módulo, servido como
``text/html;profile=mcp-app``. Cliente que suporta a extensão mostra o
painel na conversa; cliente sem suporte ignora o metadado e a resposta
textual continua completa — o painel lê exatamente os mesmos campos da
resposta da ferramenta (``structuredContent``), sem cálculo paralelo e
sem número novo: IDEB sempre com ano e cobertura de escolas com IDEB
divulgado, infraestrutura e itens essenciais com percentual e
denominador, inclusão só com os agregados declarados.

O HTML é um documento único e autossuficiente: nenhum recurso externo,
nenhuma chamada de rede própria. A conversa com o cliente é JSON-RPC 2.0
sobre ``postMessage`` (``ui/initialize``,
``ui/notifications/initialized``, ``ui/notifications/tool-input``,
``ui/notifications/tool-result``) e os seletores chamam as próprias
ferramentas do servidor via ``tools/call`` pelo cliente. Copiar usa o
campo ``cartao_compartilhavel`` como veio, com cidade, ano, denominador,
limites e fonte.

Honestidade da fonte também no visual: ano do Censo e do IDEB lado a
lado, denominador e cobertura visíveis, ausência de IDEB nunca vira
zero, estado vazio honesto, sem ranking de qualidade nem recomendação
de matrícula, sem lista de escolas "inclusivas" e nenhuma informação
transmitida só por cor (sempre com palavra e número).
"""

from __future__ import annotations

URI_PAINEL = "ui://escola-da-minha-cidade/painel-da-cidade.html"
MIME_PAINEL = "text/html;profile=mcp-app"

# Metadado da ferramenta: o cliente lê o recurso e o mostra junto do
# resultado. Sem suporte à extensão, o metadado é ignorado.
META_FERRAMENTA_PAINEL = {"ui": {"resourceUri": URI_PAINEL}}

# Metadado do recurso: sem domínios externos (o documento é autossuficiente
# e não busca nada fora), com borda preferida do cliente.
META_RECURSO_PAINEL = {
    "ui": {
        "csp": {"connectDomains": [], "resourceDomains": []},
        "prefersBorder": True,
    }
}

_HTML = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Escola da Minha Cidade — painel da cidade</title>
<style>
  :root {
    color-scheme: light dark;
    --fundo: #ffffff; --texto: #14202b; --suave: #42566b;
    --cartao: #f2f6fa; --borda: #b9c9d8; --destaque: #0b4f8a;
    --alerta-fundo: #fdf3d7; --alerta-texto: #5c4300; --foco: #0b4f8a;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --fundo: #10181f; --texto: #eef4f9; --suave: #b8c9d8;
      --cartao: #1a2631; --borda: #3d5468; --destaque: #7db9e8;
      --alerta-fundo: #3a2f10; --alerta-texto: #ffe9a8; --foco: #7db9e8;
    }
  }
  html[data-tema="dark"] {
    --fundo: #10181f; --texto: #eef4f9; --suave: #b8c9d8;
    --cartao: #1a2631; --borda: #3d5468; --destaque: #7db9e8;
    --alerta-fundo: #3a2f10; --alerta-texto: #ffe9a8; --foco: #7db9e8;
  }
  html[data-tema="light"] {
    --fundo: #ffffff; --texto: #14202b; --suave: #42566b;
    --cartao: #f2f6fa; --borda: #b9c9d8; --destaque: #0b4f8a;
    --alerta-fundo: #fdf3d7; --alerta-texto: #5c4300; --foco: #0b4f8a;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 16px; background: var(--fundo); color: var(--texto);
    font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
  }
  h1 { font-size: 19px; margin: 0 0 2px; }
  h2 { font-size: 16px; margin: 18px 0 6px; }
  .sub { color: var(--suave); margin: 0 0 14px; }
  form {
    display: flex; flex-wrap: wrap; gap: 10px; align-items: end;
    padding: 12px; border: 1px solid var(--borda); border-radius: 12px;
    background: var(--cartao);
  }
  label { display: flex; flex-direction: column; gap: 4px; font-weight: 600; }
  select, input, button {
    font: inherit; color: var(--texto); background: var(--fundo);
    border: 1px solid var(--borda); border-radius: 8px; padding: 8px 10px;
  }
  input#cidade { min-width: 170px; }
  input#uf { width: 72px; text-transform: uppercase; }
  button { cursor: pointer; font-weight: 700; }
  button.primario { background: var(--destaque); color: var(--fundo); border-color: var(--destaque); }
  button[disabled] { opacity: .55; cursor: wait; }
  :focus-visible { outline: 3px solid var(--foco); outline-offset: 2px; }
  .grade {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 10px; margin-top: 14px;
  }
  .metrica {
    border: 1px solid var(--borda); border-radius: 12px;
    background: var(--cartao); padding: 12px;
  }
  .metrica .rotulo { color: var(--suave); font-size: 13px; font-weight: 700;
    text-transform: uppercase; letter-spacing: .04em; }
  .metrica .valor { font-size: 24px; font-weight: 800; margin: 2px 0; }
  .metrica .detalhe { color: var(--suave); font-size: 13px; }
  .barra {
    height: 10px; border: 1px solid var(--borda); border-radius: 6px;
    background: var(--fundo); overflow: hidden; margin: 6px 0 2px;
  }
  .barra > span { display: block; height: 100%; background: var(--destaque); }
  .alerta {
    margin-top: 12px; padding: 10px 12px; border-radius: 10px;
    background: var(--alerta-fundo); color: var(--alerta-texto);
    border: 1px solid var(--borda); font-weight: 600;
  }
  .vazio {
    margin-top: 14px; padding: 14px; border: 1px dashed var(--borda);
    border-radius: 12px; background: var(--cartao);
  }
  ul.linhas { list-style: none; margin: 0; padding: 0; }
  ul.linhas li {
    display: flex; justify-content: space-between; gap: 12px;
    padding: 8px 10px; border-bottom: 1px solid var(--borda);
  }
  .acoes { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }
  pre {
    white-space: pre-wrap; word-break: break-word; background: var(--cartao);
    border: 1px solid var(--borda); border-radius: 12px; padding: 12px;
  }
  footer { margin-top: 16px; color: var(--suave); font-size: 13px; }
  footer a { color: var(--destaque); }
  .sr-only {
    position: absolute; width: 1px; height: 1px; overflow: hidden;
    clip: rect(0 0 0 0); white-space: nowrap;
  }
</style>
</head>
<body>
<main>
  <h1>Escola da Minha Cidade — painel da cidade</h1>
  <p class="sub">Raio-x da educação, itens essenciais e inclusão e
  educação especial da cidade, nos dados abertos do INEP (Censo Escolar
  e IDEB), sempre com ano, denominador e cobertura. Sem ranking de
  qualidade nem recomendação de matrícula.</p>

  <form id="seletores" aria-label="Escolher cidade, rede e etapa">
    <label for="cidade">Cidade
      <input id="cidade" name="cidade" type="text" autocomplete="off"
             placeholder="Ex.: Vitória">
    </label>
    <label for="uf">UF
      <input id="uf" name="uf" type="text" maxlength="2" autocomplete="off"
             placeholder="ES">
    </label>
    <label for="rede">Rede
      <select id="rede" name="rede">
        <option value="">Todas as redes</option>
        <option value="publica">Pública (federal, estadual e municipal)</option>
        <option value="municipal">Municipal</option>
        <option value="estadual">Estadual</option>
        <option value="federal">Federal</option>
        <option value="privada">Privada</option>
      </select>
    </label>
    <label for="etapa">Etapa
      <select id="etapa" name="etapa">
        <option value="">Todas as etapas</option>
        <option value="creche">Creche</option>
        <option value="pre_escola">Pré-escola</option>
        <option value="anos_iniciais">Fundamental — anos iniciais</option>
        <option value="anos_finais">Fundamental — anos finais</option>
        <option value="ensino_medio">Ensino médio</option>
        <option value="eja">EJA</option>
      </select>
    </label>
    <button type="submit" class="primario" id="ver-raio-x">Raio-x da cidade</button>
    <button type="button" id="ver-essenciais">Itens essenciais</button>
    <button type="button" id="ver-inclusao">Inclusão e educação especial</button>
  </form>

  <p id="status" class="sr-only" role="status" aria-live="polite"></p>
  <section id="resultado" aria-label="Resultado da consulta">
    <div class="vazio"><strong>Aguardando a consulta…</strong>
    <p>Escolha a cidade acima, ou peça o raio-x, os itens essenciais ou a
    inclusão na conversa. Sem suporte ao painel, a resposta textual
    continua completa.</p></div>
  </section>

  <div class="acoes">
    <button type="button" id="copiar" disabled>Copiar cartão textual</button>
  </div>

  <footer>
    <p>Fonte: INEP — Censo Escolar e IDEB (dados abertos). Dado anual
    (Censo) e bienal (IDEB); o ano de cada número vai declarado. IDEB
    reflete contexto socioeconômico e participação, não só a escola:
    ausência de IDEB divulgado nunca é zero. Sem endereço, bairro ou CEP
    na fonte; ENEM por escola não é divulgado pelo INEP desde 2015. Sem
    ranking de qualidade, sem lista de escolas "inclusivas" e sem
    recomendação de matrícula.</p>
    <p><a href="https://gersonfreire.github.io/" target="_blank" rel="noopener">Vitrine do projeto</a>
    · <a href="https://github.com/gersonfreire/escola-da-minha-cidade-mcp" target="_blank" rel="noopener">Código e documentação</a></p>
  </footer>
</main>
<script>
"use strict";
var cartaoTexto = "";
var proximoId = 1;
var pendentes = {};
var inicializado = false;

function escapar(texto) {
  return String(texto == null ? "" : texto)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
function numero(valor) {
  if (typeof valor !== "number" || !isFinite(valor)) return "—";
  return valor.toLocaleString("pt-BR");
}
function decimal(valor, casas) {
  if (typeof valor !== "number" || !isFinite(valor)) return "—";
  return valor.toFixed(casas == null ? 1 : casas).replace(".", ",");
}
function pct(valor) {
  if (typeof valor !== "number" || !isFinite(valor)) return "—";
  return decimal(valor, 1) + "%";
}
function barra(percentual, rotulo) {
  if (typeof percentual !== "number" || !isFinite(percentual)) return "";
  var largura = Math.max(0, Math.min(100, percentual));
  return '<div class="barra" role="img" aria-label="' + escapar(rotulo) +
    '"><span style="width:' + largura + '%"></span></div>';
}
function metrica(rotulo, valor, detalhe, percentual) {
  return '<div class="metrica"><div class="rotulo">' + escapar(rotulo) +
    '</div><div class="valor">' + escapar(valor) + "</div>" +
    barra(percentual, rotulo + ": " + valor) +
    '<div class="detalhe">' + escapar(detalhe || "") + "</div></div>";
}
function cidadeUf(dados) {
  var municipio = dados.municipio || {};
  return (municipio.nome || "") + "/" + (municipio.uf || "");
}
function alertasHtml(dados) {
  var html = "";
  (dados.alertas || []).forEach(function (alerta) {
    html += '<p class="alerta" role="note">⚠ ' + escapar(alerta) + "</p>";
  });
  (dados.parcial_motivos || []).forEach(function (motivo) {
    html += '<p class="alerta" role="note">⚠ Parcial: ' +
      escapar(motivo) + "</p>";
  });
  return html;
}

function enviar(mensagem) { window.parent.postMessage(mensagem, "*"); }
function requisitar(metodo, params) {
  return new Promise(function (resolver, rejeitar) {
    var id = proximoId++;
    pendentes[id] = { resolver: resolver, rejeitar: rejeitar };
    enviar({ jsonrpc: "2.0", id: id, method: metodo, params: params || {} });
  });
}
function notificar(metodo, params) {
  enviar({ jsonrpc: "2.0", method: metodo, params: params || {} });
}
function avisarTamanho() {
  if (!inicializado) return;
  notificar("ui/notifications/size-changed", {
    width: document.documentElement.scrollWidth,
    height: document.documentElement.scrollHeight
  });
}
function status(texto) {
  document.getElementById("status").textContent = texto;
}

function extrairDados(resultado) {
  if (!resultado) return null;
  if (resultado.structuredContent) {
    var estruturado = resultado.structuredContent;
    /* O servidor envolve o retorno em { result: { ... } }. */
    if (estruturado.result && typeof estruturado.result === "object") {
      return estruturado.result;
    }
    return estruturado;
  }
  var conteudo = resultado.content || [];
  for (var i = 0; i < conteudo.length; i++) {
    if (conteudo[i] && conteudo[i].type === "text") {
      try { return JSON.parse(conteudo[i].text); } catch (e) { /* segue */ }
    }
  }
  return resultado;
}

function definirCartao(dados) {
  cartaoTexto = (dados && dados.cartao_compartilhavel) || "";
  document.getElementById("copiar").disabled = !cartaoTexto;
}

function renderizarErro(dados) {
  definirCartao(null);
  var html = '<div class="vazio" role="note"><strong>Sem dado nesta ' +
    "consulta.</strong><p>" + escapar(dados.erro) + "</p>";
  if (dados.instrucao) {
    html += "<p>" + escapar(dados.instrucao) + "</p>";
  }
  var candidatos = dados.candidatos || [];
  if (candidatos.length) {
    html += "<p>Municípios com esse nome: " + escapar(candidatos.map(
      function (c) { return c.nome + "/" + c.uf; }).join(", ")) +
      ". Informe a UF.</p>";
  }
  html += "<p>Nenhum número é estimado; a resposta textual da " +
    "ferramenta continua valendo.</p></div>";
  document.getElementById("resultado").innerHTML = html;
  status("Sem dado nesta consulta. " + dados.erro);
}

function renderizarRaioX(dados) {
  definirCartao(dados);
  var rede = dados.rede_escolar || {};
  var ideb = dados.ideb || {};
  var infra = dados.infraestrutura || {};
  var html = "<h2>Raio-x da educação de " + escapar(cidadeUf(dados)) +
    "</h2>";
  html += '<p class="sub">Censo Escolar de ' + escapar(dados.ano_censo) +
    " · IDEB de " + escapar(dados.ano_ideb) +
    (dados.ano_rendimento
      ? " · taxas de rendimento de " + escapar(dados.ano_rendimento)
      : "") + " · fonte INEP</p>";
  if (rede.erro) {
    html += '<div class="vazio"><strong>Rede escolar indisponível ' +
      "nesta resposta.</strong><p>" + escapar(rede.erro) + "</p></div>";
  } else {
    html += '<div class="grade">';
    html += metrica("Escolas em atividade",
      numero(rede.total_escolas_em_atividade),
      "Censo de " + dados.ano_censo);
    html += metrica("Matrículas declaradas", numero(rede.matriculas_total),
      numero(rede.escolas_sem_matriculas_declaradas) +
      " escola(s) sem matrículas declaradas");
    html += metrica("Alunos por turma", decimal(rede.alunos_por_turma, 2),
      numero(rede.turmas_total) +
      " turmas declaradas (total da escola, não por etapa)");
    html += metrica("Alunos por docente", decimal(rede.alunos_por_docente, 2),
      numero(rede.docentes_total) +
      " docentes declarados (quem trabalha em duas escolas conta nas duas)");
    html += "</div>";
    var porRede = rede.por_rede || {};
    var redes = Object.keys(porRede);
    if (redes.length) {
      html += "<h2>Escolas por rede</h2><ul class=\"linhas\">";
      redes.forEach(function (nome) {
        html += "<li><span>Rede " + escapar(nome) + "</span><strong>" +
          escapar(numero(porRede[nome])) + " escola(s)</strong></li>";
      });
      html += "</ul>";
    }
  }
  html += "<h2>IDEB por etapa e rede, com cobertura</h2>";
  if (ideb.erro) {
    html += '<div class="vazio"><strong>IDEB indisponível nesta ' +
      "resposta.</strong><p>" + escapar(ideb.erro) + "</p></div>";
  } else {
    var cobertura = {};
    (ideb.cobertura_escolas || []).forEach(function (linha) {
      cobertura[linha.etapa] = linha;
    });
    var series = (ideb.series || []).filter(function (serie) {
      return serie.ultimo_ideb != null;
    });
    if (!series.length) {
      html += '<div class="vazio"><strong>Sem IDEB divulgado neste ' +
        "recorte.</strong><p>Ausência de IDEB divulgado nunca é " +
        "zero.</p></div>";
    } else {
      html += '<ul class="linhas">';
      series.forEach(function (serie) {
        var cob = cobertura[serie.etapa] || {};
        var detalheCobertura = cob.escolas_no_arquivo
          ? " · cobertura: " + numero(cob.escolas_com_ideb_divulgado) +
            " de " + numero(cob.escolas_no_arquivo) +
            " escolas com IDEB divulgado em " + cob.ano
          : "";
        html += "<li><span>" + escapar(serie.rotulo || serie.etapa) +
          " · rede " + escapar(serie.rede) + " · " +
          escapar(serie.ultimo_ano_com_ideb) + escapar(detalheCobertura) +
          "</span><strong>IDEB " + escapar(decimal(serie.ultimo_ideb, 1)) +
          "</strong></li>";
      });
      html += "</ul>";
    }
  }
  html += "<h2>Infraestrutura declarada</h2>";
  if (infra.erro) {
    html += '<div class="vazio"><strong>Infraestrutura indisponível ' +
      "nesta resposta.</strong><p>" + escapar(infra.erro) + "</p></div>";
  } else {
    html += '<div class="grade">';
    (infra.itens || []).forEach(function (item) {
      if (item.disponivel_na_base === false) {
        html += metrica(item.rotulo, "—",
          "indisponível na base que respondeu, nunca zero");
      } else {
        html += metrica(item.rotulo, pct(item.percentual),
          numero(item.escolas_com) + " de " + numero(item.denominador) +
          " escolas que declararam · " + numero(item.sem_informacao) +
          " sem informação", item.percentual);
      }
    });
    html += "</div>";
  }
  html += alertasHtml(dados);
  document.getElementById("resultado").innerHTML = html;
  status("Raio-x de " + cidadeUf(dados) + " atualizado.");
}

function renderizarEssenciais(dados) {
  definirCartao(dados);
  var html = "<h2>Itens essenciais em " + escapar(cidadeUf(dados)) +
    "</h2>";
  html += '<p class="sub">Censo Escolar de ' + escapar(dados.ano_censo) +
    " · " + numero(dados.universo_escolas) +
    " escola(s) em atividade no recorte · fonte INEP</p>";
  html += '<div class="grade">';
  (dados.itens || []).forEach(function (item) {
    html += metrica(item.rotulo,
      pct(item.percentual_sem_o_item_entre_as_que_declararam) + " sem o item",
      numero(item.escolas_sem_o_item_declarado) + " de " +
      numero(item.escolas_que_declararam) +
      " escolas que declararam · " +
      numero(item.escolas_sem_declaracao) +
      " sem declaração (sem declaração nunca é 'não tem')",
      item.percentual_sem_o_item_entre_as_que_declararam);
  });
  html += "</div>";
  html += alertasHtml(dados);
  document.getElementById("resultado").innerHTML = html;
  status("Itens essenciais de " + cidadeUf(dados) + " atualizados.");
}

function renderizarInclusao(dados) {
  definirCartao(dados);
  var resumo = dados.resumo || {};
  var html = "<h2>Inclusão e educação especial em " +
    escapar(cidadeUf(dados)) + "</h2>";
  html += '<p class="sub">Censo Escolar de ' + escapar(dados.ano_censo) +
    " · " + numero(dados.universo_escolas) +
    " escola(s) em atividade no recorte · só agregados declarados, " +
    "sem identificar aluno nem escola · fonte INEP</p>";
  if (!dados.inclusao_disponivel) {
    html += '<div class="vazio"><strong>Matrículas de educação ' +
      "especial indisponíveis na base que respondeu.</strong><p>" +
      escapar(resumo.motivo_indisponivel ||
        "Nenhum número de inclusão é estimado a partir dela.") +
      "</p></div>";
  } else if (!dados.universo_escolas) {
    html += '<div class="vazio"><strong>Nenhuma escola em atividade ' +
      "neste recorte.</strong><p>Agregados indisponíveis, nunca " +
      "zero.</p></div>";
  } else {
    var aee = (resumo.atendimento_educacional_especializado || {})
      .entre_escolas_com_matricula_educacao_especial || {};
    html += '<div class="grade">';
    html += metrica("Matrículas de educação especial",
      numero(resumo.matriculas_educacao_especial),
      pct(resumo.percentual_educacao_especial_sobre_total_pareado) +
      " de " + numero(resumo.matriculas_total_pareado) +
      " matrículas pareadas",
      resumo.percentual_educacao_especial_sobre_total_pareado);
    html += metrica("Em classe comum",
      pct((resumo.classe_comum || {})
        .percentual_sobre_classe_comum_mais_exclusiva_pareado),
      numero((resumo.classe_comum || {}).matriculas) +
      " matrículas declaradas",
      (resumo.classe_comum || {})
        .percentual_sobre_classe_comum_mais_exclusiva_pareado);
    html += metrica("Em classe exclusiva",
      pct((resumo.classe_exclusiva || {})
        .percentual_sobre_classe_comum_mais_exclusiva_pareado),
      numero((resumo.classe_exclusiva || {}).matriculas) +
      " matrículas declaradas",
      (resumo.classe_exclusiva || {})
        .percentual_sobre_classe_comum_mais_exclusiva_pareado);
    html += metrica("Escolas com alguma matrícula de educação especial",
      numero(resumo.escolas_com_alguma_matricula_educacao_especial) +
      " de " + numero(resumo.denominador_escolas_declaradas),
      "escolas que declararam · cobertura de declaração de " +
      pct(resumo.cobertura_declaracao_percentual),
      resumo.percentual_escolas_com_alguma_matricula_educacao_especial);
    html += metrica("AEE oferecido, entre essas escolas",
      numero(aee.oferecem) + " de " +
      numero(aee.denominador_escolas_que_declararam),
      pct(aee.percentual_oferecem_sobre_declararam) +
      " das que declararam a oferta · " +
      numero(aee.nao_oferecem_declarado) +
      " declararam não oferecer · " + numero(aee.sem_informacao) +
      " sem informação",
      aee.percentual_oferecem_sobre_declararam);
    html += "</div>";
    html += "<h2>Por etapa</h2><ul class=\"linhas\">";
    (dados.por_etapa || []).forEach(function (linha) {
      html += "<li><span>" + escapar(linha.rotulo) + " · " +
        numero(linha.escolas_que_oferecem) + " de " +
        numero(linha.denominador_escolas) +
        " escolas oferecem a etapa</span><strong>" +
        escapar(numero(linha.matriculas_educacao_especial_etapa)) +
        " matrícula(s) de educação especial (" +
        escapar(pct(linha
          .percentual_educacao_especial_etapa_sobre_matriculas_etapa_pareado)) +
        " do pareado)</strong></li>";
    });
    html += "</ul>";
    html += "<h2>Acessibilidade entre as escolas com matrícula de " +
      "educação especial</h2><div class=\"grade\">";
    (resumo.contexto_entre_escolas_com_matricula_educacao_especial || [])
      .forEach(function (item) {
        if (item.disponivel_na_base === false) {
          html += metrica(item.rotulo, "—",
            "indisponível na base que respondeu, nunca zero");
        } else {
          html += metrica(item.rotulo, pct(item.percentual),
            numero(item.escolas_com) + " de " +
            numero(item.denominador) + " escolas que declararam · " +
            numero(item.sem_informacao) + " sem informação",
            item.percentual);
        }
      });
    html += "</div>";
  }
  html += alertasHtml(dados);
  document.getElementById("resultado").innerHTML = html;
  status("Inclusão de " + cidadeUf(dados) + " atualizada.");
}

function renderizar(dados) {
  if (!dados) return;
  if (dados.erro) { renderizarErro(dados); }
  else if (dados.conteudo && dados.formato) {
    definirCartao(null);
    document.getElementById("resultado").innerHTML =
      "<pre>" + escapar(dados.conteudo) + "</pre>";
    status("Exportação recebida.");
  }
  else if (dados.rede_escolar || dados.ideb) { renderizarRaioX(dados); }
  else if (dados.itens && dados.universo_escolas != null &&
           dados.resumo == null) { renderizarEssenciais(dados); }
  else if (dados.resumo && dados.por_etapa) { renderizarInclusao(dados); }
  else {
    definirCartao(dados);
    document.getElementById("resultado").innerHTML =
      '<div class="vazio"><strong>Resposta recebida.</strong><p>' +
      "O painel mostra o raio-x, os itens essenciais e a inclusão; " +
      "a resposta textual da ferramenta continua completa.</p></div>";
    status("Resposta recebida.");
  }
  avisarTamanho();
}

function preencherSeletores(argumentos) {
  if (!argumentos) return;
  if (argumentos.cidade) {
    document.getElementById("cidade").value = argumentos.cidade;
  }
  if (argumentos.uf) document.getElementById("uf").value = argumentos.uf;
  ["rede", "etapa"].forEach(function (campo) {
    var seletor = document.getElementById(campo);
    var valor = argumentos[campo];
    if (!valor) return;
    for (var i = 0; i < seletor.options.length; i++) {
      if (seletor.options[i].value === valor) seletor.value = valor;
    }
  });
}

function chamarFerramenta(nome, argumentos) {
  var botoes = [document.getElementById("ver-raio-x"),
                document.getElementById("ver-essenciais"),
                document.getElementById("ver-inclusao")];
  botoes.forEach(function (b) { b.disabled = true; });
  status("Consultando os dados abertos do INEP…");
  return requisitar("tools/call", { name: nome, arguments: argumentos })
    .then(function (resultado) { renderizar(extrairDados(resultado)); })
    .catch(function (erro) {
      renderizarErro({ erro: "A consulta pelo painel falhou (" +
        ((erro && erro.message) || erro) +
        "). A resposta textual da ferramenta continua valendo." });
    })
    .then(function () { botoes.forEach(function (b) { b.disabled = false; }); });
}

function argumentosDoFormulario(comRedeEtapa) {
  var cidade = document.getElementById("cidade").value.trim();
  var uf = document.getElementById("uf").value.trim().toUpperCase();
  if (!cidade) {
    renderizarErro({ erro: "Informe a cidade para ver o painel." });
    document.getElementById("cidade").focus();
    return null;
  }
  var argumentos = { cidade: cidade };
  if (uf) argumentos.uf = uf;
  if (comRedeEtapa) {
    var rede = document.getElementById("rede").value;
    var etapa = document.getElementById("etapa").value;
    if (rede) argumentos.rede = rede;
    if (etapa) argumentos.etapa = etapa;
  }
  return argumentos;
}

document.getElementById("seletores").addEventListener("submit", function (evento) {
  evento.preventDefault();
  var argumentos = argumentosDoFormulario(false);
  if (argumentos) chamarFerramenta("raio_x_educacao_cidade", argumentos);
});
document.getElementById("ver-essenciais").addEventListener("click", function () {
  var argumentos = argumentosDoFormulario(true);
  if (argumentos) {
    chamarFerramenta("escolas_sem_itens_essenciais_cidade", argumentos);
  }
});
document.getElementById("ver-inclusao").addEventListener("click", function () {
  var argumentos = argumentosDoFormulario(true);
  if (argumentos) {
    chamarFerramenta("inclusao_educacao_especial_cidade", argumentos);
  }
});
document.getElementById("copiar").addEventListener("click", function () {
  if (!cartaoTexto) return;
  function feito() { status("Cartão textual copiado, com fonte, ano e limites."); }
  function manual() {
    var area = document.createElement("textarea");
    area.value = cartaoTexto;
    area.setAttribute("readonly", "");
    area.style.position = "absolute"; area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    try { document.execCommand("copy"); feito(); }
    catch (e) { status("Não deu para copiar automaticamente; o cartão textual está na resposta da ferramenta."); }
    document.body.removeChild(area);
  }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(cartaoTexto).then(feito, manual);
  } else { manual(); }
});

window.addEventListener("message", function (evento) {
  var mensagem = evento.data;
  if (!mensagem || mensagem.jsonrpc !== "2.0") return;
  if (mensagem.id != null && pendentes[mensagem.id]) {
    var pendente = pendentes[mensagem.id];
    delete pendentes[mensagem.id];
    if (mensagem.error) pendente.rejeitar(mensagem.error);
    else pendente.resolver(mensagem.result);
    return;
  }
  if (mensagem.method === "ui/notifications/tool-input") {
    preencherSeletores(mensagem.params && mensagem.params.arguments);
  } else if (mensagem.method === "ui/notifications/tool-result") {
    var params = mensagem.params || {};
    renderizar(extrairDados(params.result || params));
  } else if (mensagem.method === "ui/notifications/host-context-changed") {
    aplicarTema(mensagem.params && mensagem.params.hostContext);
  }
});

function aplicarTema(contexto) {
  if (contexto && (contexto.theme === "dark" || contexto.theme === "light")) {
    document.documentElement.setAttribute("data-tema", contexto.theme);
  }
}

requisitar("ui/initialize", {
  protocolVersion: "2026-01-26",
  appInfo: { name: "escola-da-minha-cidade-painel", version: "__VERSAO__" },
  appCapabilities: {}
}).then(function (resultado) {
  aplicarTema(resultado && resultado.hostContext);
  inicializado = true;
  notificar("ui/notifications/initialized", {});
  avisarTamanho();
}).catch(function () {
  /* Sem cliente MCP Apps, o documento aberto sozinho só mostra os
     seletores; a resposta textual da ferramenta é o caminho completo. */
  status("Painel sem cliente compatível: use a resposta textual da ferramenta.");
});
</script>
</body>
</html>
"""


def html_painel(versao: str) -> str:
    """Documento do painel com a versão do servidor no ``ui/initialize``."""
    return _HTML.replace("__VERSAO__", versao)
