"""Painel visual interativo (MCP App) da cidade, issue #14.

O painel lê exatamente os campos das respostas textuais do raio-x
(IDEB com cobertura, infraestrutura com denominador), dos itens
essenciais e da inclusão (agregados de educação especial, AEE e
acessibilidade) — os testes cobrem esse contrato, o registro MCP
Apps (``_meta.ui.resourceUri`` + recurso ``ui://``), o fallback
textual completo e a renderização do documento quando há Node
disponível. Sem cliente MCP Apps real, a limitação é declarada na
documentação; aqui o documento é executado com DOM mínimo.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import consultas, painel, server


@pytest.fixture(scope="module")
def base(tmp_path_factory) -> Path:
    return gerar_base(tmp_path_factory.mktemp("painel"))


def test_registro_mcp_apps_nas_tres_ferramentas_e_no_recurso():
    ferramentas = {f.name: f for f in asyncio.run(server.mcp.list_tools())}
    for nome in (
        "raio_x_educacao_cidade",
        "escolas_sem_itens_essenciais_cidade",
        "inclusao_educacao_especial_cidade",
    ):
        assert ferramentas[nome].meta == {
            "ui": {
                "resourceUri": "ui://escola-da-minha-cidade/"
                "painel-da-cidade.html"
            }
        }
    # Só as três ferramentas do painel declaram interface.
    com_painel = {nome for nome, f in ferramentas.items() if f.meta}
    assert com_painel == {
        "raio_x_educacao_cidade",
        "escolas_sem_itens_essenciais_cidade",
        "inclusao_educacao_especial_cidade",
    }

    recursos = asyncio.run(server.mcp.list_resources())
    assert len(recursos) == 1
    recurso = recursos[0]
    assert str(recurso.uri) == painel.URI_PAINEL
    assert recurso.mime_type == "text/html;profile=mcp-app"
    assert recurso.meta == painel.META_RECURSO_PAINEL

    conteudos = asyncio.run(server.mcp.read_resource(painel.URI_PAINEL))
    assert len(conteudos) == 1
    assert conteudos[0].mime_type == "text/html;profile=mcp-app"
    assert conteudos[0].content.startswith("<!DOCTYPE html>")


def test_documento_do_painel_protocolo_seletores_e_acessibilidade():
    html = painel.html_painel("0.0.0-teste")
    # Protocolo MCP Apps: handshake, entrada, resultado e chamadas.
    for trecho in (
        '"ui/initialize"',
        '"ui/notifications/initialized"',
        '"ui/notifications/tool-input"',
        '"ui/notifications/tool-result"',
        '"tools/call"',
        '"raio_x_educacao_cidade"',
        '"escolas_sem_itens_essenciais_cidade"',
        '"inclusao_educacao_especial_cidade"',
        "structuredContent",
        "cartao_compartilhavel",
        "cobertura_escolas",
        "percentual_sem_o_item_entre_as_que_declararam",
        "matriculas_educacao_especial",
        "atendimento_educacional_especializado",
    ):
        assert trecho in html
    # Seletores rotulados e operáveis por teclado, copiar e estado vazio.
    for trecho in (
        '<label for="cidade">',
        '<label for="uf">',
        '<label for="rede">',
        '<label for="etapa">',
        'id="copiar"',
        "Copiar cartão textual",
        "Aguardando a consulta",
        "Sem dado nesta consulta",
        "Nenhum número é estimado",
        'aria-live="polite"',
        ":focus-visible",
        "prefers-color-scheme: dark",
        # Limites visíveis no próprio documento.
        "Fonte: INEP",
        "ENEM por escola não é divulgado pelo INEP desde 2015",
        "ranking de",
        "sem lista de escolas",
        "recomendação de",
        "Ausência de IDEB divulgado nunca é",
    ):
        assert trecho in html
    # Documento autossuficiente: nenhum script/estilo/fonte externos.
    assert "<script src" not in html
    assert "<link" not in html
    assert "@import" not in html
    assert "url(" not in html
    texto = html.lower()
    for proibido in (
        "recomendamos", "recomendo", "melhor escola", "vale a pena",
        "imperdível", "aproveite", "matricule",
    ):
        assert proibido not in texto


def test_fallback_textual_completo_e_exportacao(base, monkeypatch):
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", str(base))
    # Sem cliente MCP Apps, as ferramentas devolvem tudo em texto/JSON.
    raio_x = server.raio_x_educacao_cidade("Vitória", "ES")
    for campo in (
        "rede_escolar", "ideb", "infraestrutura", "alertas", "fonte",
    ):
        assert campo in raio_x
    assert raio_x["ideb"]["cobertura_escolas"]
    essenciais = server.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES"
    )
    assert essenciais["itens"]
    assert essenciais["cartao_compartilhavel"]
    inclusao = server.inclusao_educacao_especial_cidade("Vitória", "ES")
    assert inclusao["resumo"]["matriculas_educacao_especial"] == 50
    assert inclusao["cartao_compartilhavel"]
    markdown = server.inclusao_educacao_especial_cidade(
        "Vitória", "ES", formato="markdown"
    )
    assert "educação especial" in markdown["conteudo"]


@pytest.mark.skipif(shutil.which("node") is None, reason="sem Node no ambiente")
def test_renderizacao_do_painel_com_node(base, tmp_path):
    """Executa o script do painel com DOM mínimo: as três visões e o erro."""
    html = painel.html_painel("0.0.0-teste")
    script = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
    raio_x = consultas.raio_x_educacao_cidade(
        "Vitória", "ES", caminho_base=base
    )
    essenciais = consultas.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES", caminho_base=base
    )
    inclusao = consultas.inclusao_educacao_especial_cidade(
        "Vitória", "ES", caminho_base=base
    )
    erro = consultas.inclusao_educacao_especial_cidade(
        "Cidade Que Não Existe", "ES", caminho_base=base
    )
    dados = {
        "raio_x": raio_x,
        "essenciais": essenciais,
        "inclusao": inclusao,
        "erro": erro,
    }
    driver = r"""
var elementos = {};
function elemento(id) {
  if (!elementos[id]) {
    elementos[id] = {
      id: id, innerHTML: "", textContent: "", value: "", disabled: false,
      style: {}, options: [{value:""},{value:"municipal"}],
      addEventListener: function () {}, focus: function () {},
      select: function () {}, setAttribute: function () {}
    };
  }
  return elementos[id];
}
var document = {
  getElementById: elemento,
  createElement: function () { return elemento("criado" + Math.random()); },
  documentElement: { scrollWidth: 600, scrollHeight: 800,
                     setAttribute: function () {} },
  body: { appendChild: function () {}, removeChild: function () {} },
  execCommand: function () { return true; }
};
var mensagens = [];
var window = {
  parent: { postMessage: function (m) { mensagens.push(m); } },
  addEventListener: function () {}
};
var navigator = {};
"""
    driver += script
    driver += r"""
var DADOS = __DADOS__;
var saida = {};
["raio_x", "essenciais", "inclusao", "erro"].forEach(function (chave) {
  renderizar(DADOS[chave]);
  saida[chave] = {
    html: elemento("resultado").innerHTML,
    copiarHabilitado: !elemento("copiar").disabled,
    cartao: cartaoTexto
  };
});
renderizar(extrairDados({ structuredContent: { result: DADOS.inclusao } }));
saida.estruturado = elemento("resultado").innerHTML;
saida.handshake = mensagens.length && mensagens[0].method;
console.log(JSON.stringify(saida));
"""
    driver = driver.replace("__DADOS__", json.dumps(dados, ensure_ascii=False))
    arquivo = tmp_path / "painel.js"
    arquivo.write_text(driver, encoding="utf-8")
    resultado = subprocess.run(
        ["node", str(arquivo)], capture_output=True, text=True, timeout=30
    )
    assert resultado.returncode == 0, resultado.stderr
    saida = json.loads(resultado.stdout)

    assert saida["handshake"] == "ui/initialize"
    # Raio-x: mesmos números da resposta textual, IDEB com cobertura.
    assert "Raio-x da educação de Vitória/ES" in saida["raio_x"]["html"]
    assert "Censo Escolar de 2025" in saida["raio_x"]["html"]
    assert "IDEB 6,5" in saida["raio_x"]["html"]
    assert "cobertura:" in saida["raio_x"]["html"]
    assert "escolas com IDEB divulgado" in saida["raio_x"]["html"]
    assert "de 2 escolas que declararam" in saida["raio_x"]["html"]
    # Raio-x não traz cartão: copiar fica desabilitado, sem inventar.
    assert saida["raio_x"]["copiarHabilitado"] is False
    # Itens essenciais: percentual sem o item com denominador.
    assert "Itens essenciais em Vitória/ES" in saida["essenciais"]["html"]
    assert "sem o item" in saida["essenciais"]["html"]
    assert "sem declaração nunca é" in saida["essenciais"]["html"]
    assert saida["essenciais"]["copiarHabilitado"] is True
    assert (
        saida["essenciais"]["cartao"] == essenciais["cartao_compartilhavel"]
    )
    # Inclusão: agregados, classe comum, AEE e acessibilidade.
    assert "Inclusão e educação especial em Vitória/ES" in saida["inclusao"]["html"]
    assert "50" in saida["inclusao"]["html"]
    assert "76,0%" in saida["inclusao"]["html"]
    assert "AEE oferecido, entre essas escolas" in saida["inclusao"]["html"]
    assert "Sala de recursos" in saida["inclusao"]["html"]
    assert saida["inclusao"]["copiarHabilitado"] is True
    # Copiar usa o cartão textual exatamente como veio.
    assert saida["inclusao"]["cartao"] == inclusao["cartao_compartilhavel"]
    # structuredContent vem envolvido em {result: {...}} pelo servidor.
    assert "76,0%" in saida["estruturado"]
    # Erro: estado vazio honesto, sem número e sem copiar.
    assert "Sem dado nesta consulta" in saida["erro"]["html"]
    assert "Nenhum número é estimado" in saida["erro"]["html"]
    assert saida["erro"]["copiarHabilitado"] is False
    assert saida["erro"]["cartao"] == ""
