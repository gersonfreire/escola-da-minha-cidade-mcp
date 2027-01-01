"""Exportação das respostas em Markdown e CSV, com a fonte dentro do conteúdo.

Mesmo padrão dos projetos irmãos: ``formato="markdown"`` devolve um
relatório pronto para colar num documento (título, parâmetros, fonte,
aviso de parcialidade e tabelas por seção) e ``formato="csv"`` devolve
uma planilha só, com números crus (vírgula separadora, ponto decimal),
fonte e aviso nas linhas ``#`` do topo e a coluna ``secao`` identificando
a parte de cada registro nas respostas combinadas. Funções puras: recebem
a resposta já consultada e não guardam relatório nenhum no servidor.

As seções são montadas de forma genérica a partir da resposta (resumo com
os campos simples, uma seção por lista ou objeto, alertas, falhas parciais
e cruzamento sugerido), para as ferramentas do MVP herdarem a exportação
sem código novo. Parcial é o que a própria resposta declara incompleto:
erro, falha parcial, motivos de parcialidade ou página faltante — o aviso
vai no envelope e dentro do próprio conteúdo, para o relatório colado num
documento não perder a ressalva.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

FORMATOS = ("json", "markdown", "csv")

TITULOS = {
    "cobertura_e_metodologia": "Escola da Minha Cidade — cobertura e metodologia",
    "escolas_da_cidade": "Escola da Minha Cidade — escolas da cidade",
    "ficha_da_escola": "Escola da Minha Cidade — ficha da escola",
    "buscar_escola_por_nome": "Escola da Minha Cidade — busca de escola por nome",
    "comparar_escolas_da_familia": "Escola da Minha Cidade — comparar escolas para a família",
    "escolas_que_avancaram_cidade": "Escola da Minha Cidade — escolas que avançaram na cidade",
    "escolas_sem_itens_essenciais_cidade": "Escola da Minha Cidade — escolas sem itens essenciais na cidade",
    "tamanho_das_turmas_cidade": "Escola da Minha Cidade — tamanho das turmas na cidade",
    "inclusao_educacao_especial_cidade": "Escola da Minha Cidade — inclusão e educação especial na cidade",
    "ideb_da_cidade": "Escola da Minha Cidade — IDEB da cidade",
    "infraestrutura_escolar": "Escola da Minha Cidade — infraestrutura escolar",
    "raio_x_educacao_cidade": "Escola da Minha Cidade — raio-x da educação da cidade",
    "comparar_educacao_cidades": "Escola da Minha Cidade — comparar a educação entre cidades",
    "evolucao_ideb_cidade": "Escola da Minha Cidade — evolução do IDEB entre ciclos",
    "rendimento_escolar_cidade": "Escola da Minha Cidade — rendimento escolar da cidade",
    "pressao_por_vagas_cidade": "Escola da Minha Cidade — pressão por vagas na cidade",
    "caminho_do_aluno_cidade": "Escola da Minha Cidade — caminho do aluno na cidade",
}

# Campos que não viram seção genérica: a fonte vai no topo do conteúdo, o
# pedido de estrela nunca entra na exportação e alertas/falhas/cruzamento
# têm seção própria.
_FORA_DAS_SECOES = {
    "fonte",
    "apoio_ao_projeto",
    "alertas",
    "falhas_parciais",
    "parcial",
    "parcial_motivos",
    "cruzamento_sugerido",
    "cruzamentos_sugeridos",
}


def normalizar_formato(formato: str | None) -> str:
    """'json' (padrão), 'markdown' ou 'csv'; qualquer outro é erro claro."""
    texto = str(formato or "json").strip().lower()
    if texto not in FORMATOS:
        raise ValueError(
            f"Formato desconhecido: {formato!r}. Use 'json' (padrão), "
            "'markdown' ou 'csv'."
        )
    return texto


# ---------------------------------------------------------------- células


def achatar(item: Any, prefixo: str = "") -> dict[str, Any]:
    """Achata um registro: objetos aninhados viram colunas com ponto.

    Listas dentro do registro viram JSON compacto numa célula só, para não
    perder o conteúdo nem quebrar a tabela (o cruzamento sugerido, por
    exemplo, viaja inteiro na linha).
    """
    if not isinstance(item, dict):
        return {prefixo or "valor": _celula(item)}
    plano: dict[str, Any] = {}
    for chave, valor in item.items():
        nome = f"{prefixo}.{chave}" if prefixo else str(chave)
        if isinstance(valor, dict) and valor:
            plano.update(achatar(valor, nome))
        else:
            plano[nome] = _celula(valor)
    return plano


def _celula(valor: Any) -> Any:
    if isinstance(valor, (list, dict)):
        return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))
    return valor


def _colunas(planos: list[dict[str, Any]]) -> list[str]:
    colunas: list[str] = []
    for plano in planos:
        for nome in plano:
            if nome not in colunas:
                colunas.append(nome)
    return colunas


def _texto(valor: Any) -> str:
    """Valor como texto da célula: número cru, sem formatação."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, (list, dict)):
        return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))
    return str(valor)


def _celula_markdown(valor: Any) -> str:
    return (
        _texto(valor)
        .replace("|", "\\|")
        .replace("\r\n", "<br>")
        .replace("\n", "<br>")
    )


def _linhas_fonte(fonte: dict[str, Any] | None) -> list[str]:
    """Resumo da fonte em linhas de texto, a partir do bloco `fonte`."""
    if not fonte:
        return []
    linhas = [f"Fonte oficial: {fonte.get('fonte_oficial', 'INEP')}"]
    if fonte.get("url_fonte"):
        linhas.append(f"URL da fonte: {fonte['url_fonte']}")
    if fonte.get("ano_censo") is not None:
        linhas.append(f"Ano do Censo Escolar: {fonte['ano_censo']}")
    if fonte.get("ano_ideb") is not None:
        linhas.append(f"Ano do IDEB: {fonte['ano_ideb']}")
    if fonte.get("ano_rendimento") is not None:
        linhas.append(f"Ano das taxas de rendimento: {fonte['ano_rendimento']}")
    base = fonte.get("base")
    if isinstance(base, dict) and base.get("tipo"):
        linhas.append(
            f"Base utilizada: {base['tipo']}"
            + (f" ({base['rotulo']})" if base.get("rotulo") else "")
        )
    if fonte.get("amostra") is not None:
        linhas.append(f"Amostra: {fonte['amostra']} registro(s)")
    if fonte.get("metodo"):
        linhas.append(f"Método: {fonte['metodo']}")
    for limitacao in fonte.get("limitacoes") or []:
        linhas.append(f"Limitação: {limitacao}")
    return linhas


# ---------------------------------------------------------------- tabelas


def _tabela(itens: list[Any]) -> list[str]:
    planos = [achatar(item) for item in itens]
    colunas = _colunas(planos)
    if not colunas:
        return ["Nenhum registro nesta seção."]
    linhas = [
        "| " + " | ".join(_celula_markdown(c) for c in colunas) + " |",
        "|" + "---|" * len(colunas),
    ]
    linhas += [
        "| " + " | ".join(_celula_markdown(plano.get(c)) for c in colunas) + " |"
        for plano in planos
    ]
    return linhas


def para_markdown_secoes(
    titulo: str,
    parametros: dict[str, Any] | None,
    secoes: list[tuple[str, list[Any]]],
    fonte: dict[str, Any] | None = None,
    aviso: str | None = None,
) -> str:
    """Relatório em Markdown: título, parâmetros, fonte, aviso e seções."""
    partes = [f"# {titulo}", ""]
    if parametros:
        partes += ["## Parâmetros da consulta", "", "| Parâmetro | Valor |", "|---|---|"]
        partes += [
            f"| {_celula_markdown(k)} | {_celula_markdown(v)} |"
            for k, v in parametros.items()
        ]
        partes.append("")
    linhas_fonte = _linhas_fonte(fonte)
    if linhas_fonte:
        partes += ["## Fonte", ""]
        partes += [f"- {linha}" for linha in linhas_fonte]
        partes.append("")
    if aviso:
        partes += [f"> **Aviso:** {aviso}", ""]
    for nome, itens in secoes:
        partes += [f"## {nome} ({len(itens)})", ""]
        partes += _tabela(itens)
        partes.append("")
    return "\n".join(partes) + "\n"


def para_csv_secoes(
    secoes: list[tuple[str, list[Any]]],
    fonte: dict[str, Any] | None = None,
    aviso: str | None = None,
) -> str:
    """CSV de uma tabela só, com a coluna ``secao`` e números crus.

    Separador vírgula e decimal em ponto, para abrir em planilha e em
    pandas sem conversão. Fonte e aviso vão nas linhas ``#`` do topo
    (``pandas.read_csv(..., comment='#')`` as ignora).
    """
    saida = io.StringIO()
    for linha in _linhas_fonte(fonte):
        saida.write(f"# {linha}\n")
    if aviso:
        saida.write(f"# Aviso: {aviso}\n")
    planos: list[dict[str, Any]] = []
    for nome, itens in secoes:
        for item in itens:
            planos.append({"secao": nome, **achatar(item)})
    colunas = _colunas(planos)
    if not colunas:
        saida.write("# Nenhum registro retornado nesta consulta.\n")
        return saida.getvalue()
    escritor = csv.writer(saida, lineterminator="\n")
    escritor.writerow(colunas)
    for plano in planos:
        escritor.writerow([_texto(plano.get(coluna)) for coluna in colunas])
    return saida.getvalue()


# ---------------------------------------------------------------- seções


def _rotulo(chave: str) -> str:
    return chave.replace("_", " ").capitalize()


def _linhas_texto(valores: Any, campo: str) -> list[dict[str, Any]]:
    if not valores:
        return []
    if isinstance(valores, str):
        valores = [valores]
    return [{campo: valor} for valor in valores]


def _secoes_e_motivos(
    resposta: dict[str, Any]
) -> tuple[list[tuple[str, list[Any]]], list[str]]:
    """Seções exportáveis da resposta e motivos de parcialidade."""
    secoes: list[tuple[str, list[Any]]] = []
    motivos: list[str] = []

    def secao(nome: str, itens: Any) -> None:
        if itens is None:
            return
        if isinstance(itens, dict):
            itens = [itens]
        if itens:
            secoes.append((nome, list(itens)))

    if "erro" in resposta:
        linha = {"erro": resposta["erro"]}
        for chave in ("instrucao", "estado"):
            if resposta.get(chave):
                linha[chave] = resposta[chave]
        secoes.append(("Erro", [linha]))
        motivos.append("a consulta não retornou o resultado pedido")

    # Resumo com os campos simples; listas e objetos viram seção própria.
    resumo = {
        chave: valor
        for chave, valor in resposta.items()
        if chave not in _FORA_DAS_SECOES
        and chave != "erro"
        and not isinstance(valor, (list, dict))
    }
    if resumo:
        secoes.append(("Resumo", [resumo]))
    for chave, valor in resposta.items():
        if chave in _FORA_DAS_SECOES or chave == "erro":
            continue
        if isinstance(valor, list):
            if valor and all(not isinstance(item, dict) for item in valor):
                secao(_rotulo(chave), _linhas_texto(valor, "valor"))
            else:
                secao(_rotulo(chave), valor)
        elif isinstance(valor, dict):
            secao(_rotulo(chave), [valor])

    secao("Alertas", _linhas_texto(resposta.get("alertas"), "alerta"))
    falhas = resposta.get("falhas_parciais") or []
    if falhas:
        secao("Falhas parciais", _linhas_texto(falhas, "falha"))
        motivos.extend(f"falha parcial: {valor}" for valor in falhas)
    for motivo in resposta.get("parcial_motivos") or []:
        if str(motivo) not in motivos:
            motivos.append(str(motivo))
    if resposta.get("parcial") and not motivos:
        motivos.append("resultado parcial, como declarado na resposta")
    if resposta.get("pode_haver_mais"):
        motivos.append("há mais registros além dos retornados nesta consulta")

    secao("Cruzamentos sugeridos", resposta.get("cruzamentos_sugeridos"))
    if resposta.get("cruzamento_sugerido"):
        secao("Cruzamento sugerido", [resposta["cruzamento_sugerido"]])
    return secoes, motivos


def exportar(
    ferramenta: str,
    parametros: dict[str, Any] | None,
    resposta: dict[str, Any],
    formato: str,
) -> dict[str, Any]:
    """Resposta exportável: conteúdo pronto, parcialidade e fonte declaradas.

    O envelope segue o padrão dos irmãos: ``formato``, ``registros``
    (linhas exportadas, somando as seções), ``parcial``, ``conteudo`` e,
    quando parcial, ``aviso`` — o mesmo aviso que vai dentro do conteúdo.
    O pedido de estrela nunca entra na exportação.
    """
    formato_ok = normalizar_formato(formato)
    secoes, motivos = _secoes_e_motivos(resposta)
    avisos = list(motivos)
    for alerta in resposta.get("alertas") or []:
        if alerta not in avisos:
            avisos.append(str(alerta))
    aviso = ". ".join(
        parte[:1].upper() + parte[1:] for parte in avisos if parte
    )
    if aviso and not aviso.endswith("."):
        aviso += "."
    fonte = resposta.get("fonte")
    parametros_limpos = {
        chave: valor
        for chave, valor in (parametros or {}).items()
        if valor is not None
    }
    if formato_ok == "csv":
        conteudo = para_csv_secoes(secoes, fonte, aviso or None)
    else:
        conteudo = para_markdown_secoes(
            TITULOS.get(ferramenta, "Escola da Minha Cidade — relatório da consulta"),
            parametros_limpos,
            secoes,
            fonte,
            aviso or None,
        )
    saida: dict[str, Any] = {
        "formato": formato_ok,
        "registros": sum(len(itens) for _, itens in secoes),
        "parcial": bool(motivos),
        "conteudo": conteudo,
    }
    if aviso:
        saida["aviso"] = aviso
    if fonte:
        saida["fonte"] = fonte
    return saida
