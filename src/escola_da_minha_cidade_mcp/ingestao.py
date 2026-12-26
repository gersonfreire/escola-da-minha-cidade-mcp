"""Pipeline de ingestão: arquivos oficiais do INEP → base local SQLite.

Baixa o Censo Escolar (ZIP anual com tabelas agregadas por escola) e os
resultados do IDEB (seis ZIPs, escolas e municípios nas três etapas),
com retomada de download (`Range`), nova tentativa com espera e
conferência de tamanho; valida o schema de cada arquivo — divergência
aborta a carga inteira, nunca carrega pela metade —, conta descartes
por motivo e publica o SQLite de forma atômica, preservando os anos de
Censo já acumulados na base anterior.

Só agregados por escola/município entram: das tabelas do Censo, apenas
as colunas do MVP são lidas (cadastro, situação, matrículas, docentes,
turmas e infraestrutura por escola). Microdados de aluno nunca são
baixados nem lidos, e a base bruta fica fora do repositório.

Medições que sustentam este desenho: docs/validacao-fonte-inep.md.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree

DESTINO_PADRAO = Path("dados/escolas.db")

URL_CENSO = "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_{ano}_.zip"
URL_CENSO_ALTERNATIVA = (
    "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_{ano}.zip"
)
URL_IDEB = "https://download.inep.gov.br/ideb/resultados/divulgacao_{etapa}_{nivel}_{ano}.zip"

ETAPAS_IDEB = ("anos_iniciais", "anos_finais", "ensino_medio")
# Nome do trecho da etapa no arquivo oficial; o do ensino médio tem uma
# grafia alternativa tentada se a primeira não existir.
_TRECHOS_ETAPA_IDEB = {
    "anos_iniciais": ("anos_iniciais",),
    "anos_finais": ("anos_finais",),
    "ensino_medio": ("ensino_medio", "medio"),
}

UFS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
}

# Colunas do MVP lidas das tabelas do Censo, por campo da base local.
# A tabela de escola é identificada pelas colunas de cadastro; as demais
# colunas são procuradas nas tabelas agregadas do ZIP (matrícula,
# docente, turma), ligadas por CO_ENTIDADE. Coluna obrigatória ausente
# em todas as tabelas aborta a carga: layout novo exige revisão, não
# chute.
COLUNAS_ESCOLA = {
    "codigo_inep": "CO_ENTIDADE",
    "nome": "NO_ENTIDADE",
    "codigo_ibge": "CO_MUNICIPIO",
    "municipio": "NO_MUNICIPIO",
    "uf": "SG_UF",
    "rede_codigo": "TP_DEPENDENCIA",
    "localizacao_codigo": "TP_LOCALIZACAO",
    "situacao_codigo": "TP_SITUACAO_FUNCIONAMENTO",
}
COLUNAS_CONTAGEM = {
    "matriculas_total": "QT_MAT_BAS",
    "matriculas_creche": "QT_MAT_INF_CRE",
    "matriculas_pre_escola": "QT_MAT_INF_PRE",
    "matriculas_anos_iniciais": "QT_MAT_FUND_AI",
    "matriculas_anos_finais": "QT_MAT_FUND_AF",
    "matriculas_ensino_medio": "QT_MAT_MED",
    "matriculas_eja": "QT_MAT_EJA",
    "docentes": "QT_DOC_BAS",
    "turmas": "QT_TUR_BAS",
}
COLUNAS_INFRAESTRUTURA = {
    "biblioteca": "IN_BIBLIOTECA",
    "laboratorio_informatica": "IN_LABORATORIO_INFORMATICA",
    "laboratorio_ciencias": "IN_LABORATORIO_CIENCIAS",
    "quadra_esportes": "IN_QUADRA_ESPORTES",
    "internet": "IN_INTERNET",
    "banda_larga": "IN_BANDA_LARGA",
    "agua_potavel": "IN_AGUA_POTAVEL",
    "banheiro_acessivel": "IN_BANHEIRO_PNE",
    "acessibilidade_corrimao": "IN_ACESSIBILIDADE_CORRIMAO",
    "acessibilidade_elevador": "IN_ACESSIBILIDADE_ELEVADOR",
    "acessibilidade_pisos_tateis": "IN_ACESSIBILIDADE_PISOS_TATEIS",
    "acessibilidade_vao_livre": "IN_ACESSIBILIDADE_VAO_LIVRE",
    "acessibilidade_rampas": "IN_ACESSIBILIDADE_RAMPAS",
    "acessibilidade_sinal_sonoro": "IN_ACESSIBILIDADE_SINAL_SONORO",
    "acessibilidade_sinal_tatil": "IN_ACESSIBILIDADE_SINAL_TATIL",
    "acessibilidade_sinal_visual": "IN_ACESSIBILIDADE_SINAL_VISUAL",
    "acessibilidade_inexistente": "IN_ACESSIBILIDADE_INEXISTENTE",
}

REDES = {"1": "federal", "2": "estadual", "3": "municipal", "4": "privada"}
LOCALIZACOES = {"1": "urbana", "2": "rural"}
SITUACOES = {
    "1": "em_atividade",
    "2": "paralisada",
    "3": "extinta_no_ano",
    "4": "extinta_anos_anteriores",
}

CAMPOS_ESCOLA = (
    list(COLUNAS_ESCOLA)
    + list(COLUNAS_CONTAGEM)
    + [f"infra_{item}" for item in COLUNAS_INFRAESTRUTURA]
)


class IngestaoError(RuntimeError):
    """Falha da carga; a base anterior, se existir, fica intacta."""


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _md5(caminho: Path) -> str:
    resumo = hashlib.md5()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


# ---------------------------------------------------------------- download


def baixar_com_retomada(
    url: str,
    destino: Path,
    *,
    tentativas: int = 4,
    espera_inicial: float = 2.0,
    abrir: Any = None,
) -> Path:
    """Baixa `url` para `destino`, retomando de onde parou.

    O servidor do INEP é lento e recusa conexão de forma intermitente
    (medido no spike): o download grava num arquivo `.part`, retoma com
    `Range` a cada nova tentativa e só renomeia para o nome final
    quando o tamanho confere com o total anunciado. Se o servidor
    ignorar o `Range` e mandar o arquivo inteiro, recomeça do zero.
    """
    abrir = abrir or urllib.request.urlopen
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(destino.suffix + ".part")
    espera = espera_inicial
    ultimo_erro: Exception | None = None
    for _ in range(max(1, tentativas)):
        ja_tem = parcial.stat().st_size if parcial.exists() else 0
        cabecalhos = {"User-Agent": "escola-da-minha-cidade-mcp (dados abertos INEP)"}
        if ja_tem:
            cabecalhos["Range"] = f"bytes={ja_tem}-"
        requisicao = urllib.request.Request(url, headers=cabecalhos)
        try:
            with abrir(requisicao, timeout=120) as resposta:
                status = getattr(resposta, "status", 200)
                total = _total_anunciado(resposta, ja_tem, status)
                modo = "ab" if ja_tem and status == 206 else "wb"
                if modo == "wb":
                    ja_tem = 0
                with parcial.open(modo) as saida:
                    while True:
                        bloco = resposta.read(256 * 1024)
                        if not bloco:
                            break
                        saida.write(bloco)
            tamanho = parcial.stat().st_size
            if total is not None and tamanho != total:
                raise IngestaoError(
                    f"Download incompleto de {url}: {tamanho} de {total} bytes."
                )
            os.replace(parcial, destino)
            return destino
        except urllib.error.HTTPError as erro:
            if erro.code in (404, 410):
                raise IngestaoError(f"Arquivo não encontrado (HTTP {erro.code}): {url}") from erro
            ultimo_erro = erro
        except (OSError, IngestaoError) as erro:
            ultimo_erro = erro
        if espera:
            time.sleep(espera)
            espera *= 2
    raise IngestaoError(
        f"Não foi possível baixar {url} após {tentativas} tentativas: {ultimo_erro}"
    )


def _total_anunciado(resposta: Any, ja_tem: int, status: int) -> int | None:
    cabecalhos = getattr(resposta, "headers", {}) or {}
    faixa = cabecalhos.get("Content-Range", "")
    correspondencia = re.search(r"/(\d+)\s*$", faixa)
    if correspondencia:
        return int(correspondencia.group(1))
    tamanho = cabecalhos.get("Content-Length")
    if tamanho and str(tamanho).isdigit():
        return int(tamanho) + (ja_tem if status == 206 else 0)
    return None


# ---------------------------------------------------------------- valores


def _texto(valor: Any) -> str:
    if isinstance(valor, float) and valor == int(valor):
        return str(int(valor))
    return str(valor or "").strip()


def _inteiro(valor: Any, descartes: Counter, campo: str) -> int | None:
    """Contagem da fonte; vazio é faltante (None), nunca zero inventado."""
    texto = _texto(valor)
    if not texto or texto == "-":
        return None
    try:
        numero = float(texto.replace(".", "").replace(",", ".")
                       if "," in texto else texto)
    except ValueError:
        descartes[f"valor_invalido:{campo}"] += 1
        return None
    if numero < 0 or numero != int(numero):
        descartes[f"valor_invalido:{campo}"] += 1
        return None
    return int(numero)


def _indicador(valor: Any, descartes: Counter, campo: str) -> int | None:
    """Indicador 0/1 da fonte; vazio é faltante (None), nunca zero."""
    texto = _texto(valor)
    if not texto or texto == "-":
        return None
    if texto in ("0", "1"):
        return int(texto)
    descartes[f"valor_invalido:{campo}"] += 1
    return None


def _decimal(valor: Any) -> float | None:
    """Número da planilha do IDEB; `-` e vazio são faltante, nunca zero."""
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = _texto(valor)
    if not texto or texto == "-":
        return None
    try:
        return float(texto.replace(".", "").replace(",", ".")
                     if "," in texto else texto)
    except ValueError:
        return None


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def _rede_ideb(valor: Any) -> str | None:
    texto = _sem_acento(_texto(valor)).lower()
    return texto or None


# ---------------------------------------------------------------- Censo


def _tabelas_csv(zf: zipfile.ZipFile) -> list[str]:
    return [
        nome
        for nome in zf.namelist()
        if nome.lower().endswith(".csv") and not nome.endswith("/")
    ]


def _cabecalho_csv(zf: zipfile.ZipFile, nome: str) -> list[str]:
    with zf.open(nome) as bruto:
        texto = io.TextIOWrapper(bruto, encoding="latin-1", newline="")
        leitor = csv.reader(texto, delimiter=";")
        for linha in leitor:
            if any(celula.strip() for celula in linha):
                return [celula.strip().upper() for celula in linha]
    return []


def _linhas_csv(
    zf: zipfile.ZipFile, nome: str, colunas: list[str]
) -> Iterable[dict[str, str]]:
    """Lê só as colunas pedidas, em fluxo, sem carregar a tabela inteira."""
    with zf.open(nome) as bruto:
        texto = io.TextIOWrapper(bruto, encoding="latin-1", newline="")
        leitor = csv.DictReader(texto, delimiter=";")
        if leitor.fieldnames is None:
            return
        mapa = {(campo or "").strip().upper(): campo for campo in leitor.fieldnames}
        for linha in leitor:
            yield {coluna: linha.get(mapa[coluna], "") for coluna in colunas}


def ler_censo(caminho_zip: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Lê as tabelas agregadas do Censo e devolve escolas + relatório.

    Valida o schema antes de ler: a tabela de escola precisa das
    colunas de cadastro e cada coluna do MVP precisa existir em alguma
    tabela agregada do ZIP. Divergência aborta a carga inteira.
    """
    descartes: Counter = Counter()
    try:
        zf = zipfile.ZipFile(caminho_zip)
    except (OSError, zipfile.BadZipFile) as erro:
        raise IngestaoError(f"ZIP do Censo ilegível ({caminho_zip}): {erro}") from erro
    with zf:
        tabelas = _tabelas_csv(zf)
        if not tabelas:
            raise IngestaoError(f"Nenhuma tabela CSV dentro de {caminho_zip}.")
        cabecalhos = {nome: _cabecalho_csv(zf, nome) for nome in tabelas}

        obrigatorias_escola = set(COLUNAS_ESCOLA.values())
        candidatas = [
            nome for nome in tabelas if obrigatorias_escola <= set(cabecalhos[nome])
        ]
        if len(candidatas) != 1:
            raise IngestaoError(
                "Tabela de escola do Censo não identificada de forma única "
                f"(candidatas: {candidatas or 'nenhuma'}); colunas de cadastro "
                f"esperadas: {sorted(obrigatorias_escola)}. Layout novo exige "
                "revisão do pipeline, a carga foi abortada."
            )
        tabela_escola = candidatas[0]

        # Cada coluna do MVP é procurada nas tabelas agregadas, na ordem
        # escola → matrícula → docente → turma → demais. A origem de
        # cada coluna fica registrada nos metadados da carga.
        def prioridade(nome: str) -> int:
            minusculo = nome.lower()
            for ordem, trecho in enumerate(
                ("escola", "matricula", "docente", "turma")
            ):
                if trecho in minusculo:
                    return ordem
            return 4

        ordenadas = sorted(tabelas, key=prioridade)
        origem_coluna: dict[str, str] = {}
        colunas_por_tabela: dict[str, list[str]] = {}
        todas = (
            list(COLUNAS_CONTAGEM.values())
            + list(COLUNAS_INFRAESTRUTURA.values())
        )
        for coluna in todas:
            for nome in ordenadas:
                if coluna in cabecalhos[nome] and "CO_ENTIDADE" in cabecalhos[nome]:
                    origem_coluna[coluna] = nome
                    colunas_por_tabela.setdefault(nome, []).append(coluna)
                    break
        faltantes = [coluna for coluna in todas if coluna not in origem_coluna]
        if faltantes:
            raise IngestaoError(
                "Colunas do MVP ausentes nas tabelas do Censo: "
                f"{sorted(faltantes)}. Layout novo exige revisão do "
                "pipeline, a carga foi abortada."
            )

        escolas: dict[str, dict[str, Any]] = {}
        linhas_lidas = 0
        for linha in _linhas_csv(
            zf, tabela_escola, list(COLUNAS_ESCOLA.values())
        ):
            linhas_lidas += 1
            codigo = re.sub(r"\D", "", _texto(linha["CO_ENTIDADE"]))
            if not codigo:
                descartes["escola_sem_codigo_inep"] += 1
                continue
            if codigo in escolas:
                descartes["escola_codigo_duplicado"] += 1
                continue
            codigo_ibge = re.sub(r"\D", "", _texto(linha["CO_MUNICIPIO"]))
            if len(codigo_ibge) != 7:
                descartes["escola_municipio_invalido"] += 1
                continue
            situacao = SITUACOES.get(_texto(linha["TP_SITUACAO_FUNCIONAMENTO"]))
            if situacao is None:
                descartes["escola_situacao_desconhecida"] += 1
                continue
            escolas[codigo] = {
                "codigo_inep": codigo,
                "nome": _texto(linha["NO_ENTIDADE"]) or None,
                "codigo_ibge": codigo_ibge,
                "municipio": _texto(linha["NO_MUNICIPIO"]) or None,
                "uf": _texto(linha["SG_UF"]).upper() or None,
                "rede_codigo": _texto(linha["TP_DEPENDENCIA"]) or None,
                "rede": REDES.get(_texto(linha["TP_DEPENDENCIA"])),
                "localizacao_codigo": _texto(linha["TP_LOCALIZACAO"]) or None,
                "localizacao": LOCALIZACOES.get(_texto(linha["TP_LOCALIZACAO"])),
                "situacao_codigo": _texto(linha["TP_SITUACAO_FUNCIONAMENTO"]),
                "situacao": situacao,
            }
        if not escolas:
            raise IngestaoError("Tabela de escola do Censo sem nenhuma escola válida.")

        campo_por_coluna = {
            **{coluna: campo for campo, coluna in COLUNAS_CONTAGEM.items()},
            **{
                coluna: f"infra_{item}"
                for item, coluna in COLUNAS_INFRAESTRUTURA.items()
            },
        }
        for nome, colunas in colunas_por_tabela.items():
            vistos: set[str] = set()
            for linha in _linhas_csv(zf, nome, ["CO_ENTIDADE", *colunas]):
                codigo = re.sub(r"\D", "", _texto(linha["CO_ENTIDADE"]))
                escola = escolas.get(codigo)
                if escola is None:
                    descartes["complementar_sem_escola"] += 1
                    continue
                if codigo in vistos:
                    descartes["complementar_codigo_duplicado"] += 1
                    continue
                vistos.add(codigo)
                for coluna in colunas:
                    campo = campo_por_coluna[coluna]
                    if coluna in COLUNAS_INFRAESTRUTURA.values():
                        escola[campo] = _indicador(linha[coluna], descartes, campo)
                    else:
                        escola[campo] = _inteiro(linha[coluna], descartes, campo)

    for escola in escolas.values():
        for campo in CAMPOS_ESCOLA:
            escola.setdefault(campo, None)
    relatorio = {
        "tabela_escola": tabela_escola,
        "tabelas_no_zip": tabelas,
        "origem_das_colunas": origem_coluna,
        "linhas_lidas_escola": linhas_lidas,
        "escolas_gravadas": len(escolas),
        "descartes_por_motivo": dict(sorted(descartes.items())),
    }
    return list(escolas.values()), relatorio


# ---------------------------------------------------------------- IDEB

_NS_PLANILHA = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _indice_coluna(referencia: str) -> int:
    letras = re.match(r"[A-Z]+", referencia or "")
    if not letras:
        return -1
    indice = 0
    for letra in letras.group(0):
        indice = indice * 26 + (ord(letra) - ord("A") + 1)
    return indice - 1


def _textos_compartilhados(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    textos: list[str] = []
    with zf.open("xl/sharedStrings.xml") as bruto:
        for _, elemento in ElementTree.iterparse(bruto, events=("end",)):
            if elemento.tag == f"{_NS_PLANILHA}si":
                textos.append(
                    "".join(
                        no.text or ""
                        for no in elemento.iter(f"{_NS_PLANILHA}t")
                    )
                )
                elemento.clear()
    return textos


def _primeira_planilha(zf: zipfile.ZipFile) -> str:
    """Caminho da primeira aba, pelo workbook; sheet1.xml como reserva."""
    nomes = set(zf.namelist())
    try:
        workbook = ElementTree.fromstring(zf.read("xl/workbook.xml"))
        relacoes = ElementTree.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        destinos = {
            rel.get("Id"): rel.get("Target") or "" for rel in relacoes
        }
        for aba in workbook.iter(f"{_NS_PLANILHA}sheet"):
            destino = destinos.get(aba.get(f"{_NS_REL}id"), "")
            caminho = destino.lstrip("/")
            if not caminho.startswith("xl/"):
                caminho = f"xl/{caminho}"
            if caminho in nomes:
                return caminho
    except (KeyError, ElementTree.ParseError):
        pass
    if "xl/worksheets/sheet1.xml" in nomes:
        return "xl/worksheets/sheet1.xml"
    raise IngestaoError("Planilha do IDEB sem aba legível (xl/worksheets).")


def _linhas_planilha(conteudo_xlsx: bytes) -> Iterable[list[Any]]:
    """Linhas da primeira aba de um .xlsx, só com a biblioteca padrão.

    Lê textos compartilhados, texto embutido e números; célula vazia
    vira None na posição dela. Em fluxo, sem carregar a planilha
    inteira — os arquivos do IDEB têm dezenas de milhares de linhas.
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(conteudo_xlsx))
    except zipfile.BadZipFile as erro:
        raise IngestaoError(f"Planilha do IDEB ilegível: {erro}") from erro
    with zf:
        compartilhados = _textos_compartilhados(zf)
        caminho = _primeira_planilha(zf)
        with zf.open(caminho) as bruto:
            for _, elemento in ElementTree.iterparse(bruto, events=("end",)):
                if elemento.tag != f"{_NS_PLANILHA}row":
                    continue
                celulas: dict[int, Any] = {}
                for celula in elemento.findall(f"{_NS_PLANILHA}c"):
                    indice = _indice_coluna(celula.get("r", ""))
                    if indice < 0:
                        continue
                    tipo = celula.get("t")
                    if tipo == "inlineStr":
                        valor: Any = "".join(
                            no.text or ""
                            for no in celula.iter(f"{_NS_PLANILHA}t")
                        )
                    else:
                        no_valor = celula.find(f"{_NS_PLANILHA}v")
                        bruto_valor = (
                            no_valor.text if no_valor is not None else None
                        )
                        if bruto_valor is None:
                            valor = None
                        elif tipo == "s":
                            posicao = int(bruto_valor)
                            valor = (
                                compartilhados[posicao]
                                if 0 <= posicao < len(compartilhados)
                                else None
                            )
                        elif tipo in ("str", "e"):
                            valor = bruto_valor
                        else:
                            valor = _decimal(bruto_valor)
                    celulas[indice] = valor
                elemento.clear()
                if not celulas:
                    yield []
                else:
                    yield [celulas.get(i) for i in range(max(celulas) + 1)]


def _xlsx_do_zip(caminho_zip: Path) -> bytes:
    """O .xlsx dentro do ZIP do IDEB, conferindo o MD5 quando ele vem junto."""
    try:
        zf = zipfile.ZipFile(caminho_zip)
    except (OSError, zipfile.BadZipFile) as erro:
        raise IngestaoError(f"ZIP do IDEB ilegível ({caminho_zip}): {erro}") from erro
    with zf:
        planilhas = [
            nome for nome in zf.namelist() if nome.lower().endswith(".xlsx")
        ]
        if len(planilhas) != 1:
            raise IngestaoError(
                f"Esperava uma planilha .xlsx em {caminho_zip}, "
                f"encontrei {len(planilhas)}."
            )
        conteudo = zf.read(planilhas[0])
        for nome in zf.namelist():
            if nome.lower().endswith(".md5"):
                esperado = _texto(zf.read(nome).decode("latin-1")).split()
                if esperado and hashlib.md5(conteudo).hexdigest() != esperado[0].lower():
                    raise IngestaoError(
                        f"MD5 da planilha não confere em {caminho_zip}; "
                        "download corrompido, carga abortada."
                    )
    return conteudo


_RE_IDEB_OBSERVADO = re.compile(r"^VL_OBSERVADO_(\d{4})$")
_RE_IDEB_RENDIMENTO = re.compile(
    r"^VL_(?:INDICADOR_RENDIMENTO|INDICADOR_REND|IND_REND|RENDIMENTO)_(\d{4})$"
)
_RE_IDEB_NOTA_MEDIA = re.compile(
    r"^VL_NOTA(?:_MEDIA|_SAEB_MEDIA|_MEDIA_PADRONIZADA)?_(\d{4})$"
)


def ler_ideb(
    caminho_zip: Path, etapa: str, nivel: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Lê um arquivo do IDEB (escolas ou municípios) em formato longo.

    O cabeçalho técnico fica depois das linhas de título (linha 10 no
    arquivo medido no spike) e há rodapé depois dos dados: o cabeçalho
    é localizado pelas colunas, e linha sem UF válida é rodapé
    descartado e contado. Valor `-` é faltante, nunca zero.
    """
    if etapa not in ETAPAS_IDEB or nivel not in ("escolas", "municipios"):
        raise IngestaoError(f"Etapa/nível do IDEB desconhecidos: {etapa}/{nivel}.")
    descartes: Counter = Counter()
    linhas = _linhas_planilha(_xlsx_do_zip(caminho_zip))
    cabecalho: list[str] | None = None
    for _ in range(20):
        try:
            linha = next(linhas)
        except StopIteration:
            break
        textos = [_texto(celula).upper() for celula in linha]
        if "SG_UF" in textos and "CO_MUNICIPIO" in textos and any(
            _RE_IDEB_OBSERVADO.match(texto) for texto in textos
        ):
            cabecalho = textos
            break
    if cabecalho is None:
        raise IngestaoError(
            f"Cabeçalho técnico do IDEB não encontrado em {caminho_zip} "
            "(esperava SG_UF, CO_MUNICIPIO e VL_OBSERVADO_<ano>). Layout "
            "novo exige revisão do pipeline, a carga foi abortada."
        )
    posicao = {nome: indice for indice, nome in enumerate(cabecalho) if nome}
    if nivel == "escolas" and "ID_ESCOLA" not in posicao:
        raise IngestaoError(
            f"Arquivo de escolas do IDEB sem ID_ESCOLA: {caminho_zip}."
        )
    if nivel == "municipios" and "REDE" not in posicao:
        raise IngestaoError(
            f"Arquivo de municípios do IDEB sem REDE: {caminho_zip}."
        )
    anos_observado = {
        int(correspondencia.group(1)): posicao[nome]
        for nome in posicao
        if (correspondencia := _RE_IDEB_OBSERVADO.match(nome))
    }
    anos_rendimento = {
        int(correspondencia.group(1)): posicao[nome]
        for nome in posicao
        if (correspondencia := _RE_IDEB_RENDIMENTO.match(nome))
    }
    anos_nota = {
        int(correspondencia.group(1)): posicao[nome]
        for nome in posicao
        if (correspondencia := _RE_IDEB_NOTA_MEDIA.match(nome))
    }

    def celula(linha: list[Any], nome: str) -> Any:
        indice = posicao.get(nome)
        if indice is None or indice >= len(linha):
            return None
        return linha[indice]

    registros: list[dict[str, Any]] = []
    chaves: set[tuple[Any, ...]] = set()
    linhas_lidas = 0
    for linha in linhas:
        linhas_lidas += 1
        uf = _texto(celula(linha, "SG_UF")).upper()
        if uf not in UFS:
            descartes["linha_sem_uf_valida"] += 1
            continue
        codigo_ibge = re.sub(r"\D", "", _texto(celula(linha, "CO_MUNICIPIO")))
        if len(codigo_ibge) != 7:
            descartes["municipio_invalido"] += 1
            continue
        base: dict[str, Any] = {
            "etapa": etapa,
            "codigo_ibge": codigo_ibge,
            "municipio": _texto(celula(linha, "NO_MUNICIPIO")) or None,
            "uf": uf,
            "rede": _rede_ideb(celula(linha, "REDE")),
        }
        if nivel == "escolas":
            codigo_inep = re.sub(r"\D", "", _texto(celula(linha, "ID_ESCOLA")))
            if not codigo_inep:
                descartes["escola_sem_codigo_inep"] += 1
                continue
            base["codigo_inep"] = codigo_inep
            base["nome_escola"] = _texto(celula(linha, "NO_ESCOLA")) or None
            chave = (codigo_inep,)
        else:
            if base["rede"] is None:
                descartes["municipio_sem_rede"] += 1
                continue
            chave = (codigo_ibge, base["rede"])
        if chave in chaves:
            descartes["chave_duplicada"] += 1
            continue
        chaves.add(chave)
        for ano, indice in sorted(anos_observado.items()):
            ideb = _decimal(linha[indice] if indice < len(linha) else None)
            rendimento = (
                _decimal(linha[anos_rendimento[ano]])
                if ano in anos_rendimento and anos_rendimento[ano] < len(linha)
                else None
            )
            nota = (
                _decimal(linha[anos_nota[ano]])
                if ano in anos_nota and anos_nota[ano] < len(linha)
                else None
            )
            # Ano sem valor fica explícito como faltante (ideb None):
            # é o denominador da cobertura e nunca vira zero.
            registros.append(
                {
                    **base,
                    "ano": ano,
                    "ideb": ideb,
                    "indicador_rendimento": rendimento,
                    "nota_saeb_media": nota,
                }
            )
    if not chaves:
        raise IngestaoError(f"Nenhuma linha válida no arquivo do IDEB {caminho_zip}.")
    relatorio = {
        "etapa": etapa,
        "nivel": nivel,
        "anos_na_serie": sorted(anos_observado),
        "componentes_encontrados": {
            "indicador_rendimento": bool(anos_rendimento),
            "nota_saeb_media": bool(anos_nota),
        },
        "linhas_lidas": linhas_lidas,
        "chaves_gravadas": len(chaves),
        "registros_gravados": len(registros),
        "descartes_por_motivo": dict(sorted(descartes.items())),
    }
    return registros, relatorio


# ---------------------------------------------------------------- base SQLite

COLUNAS_DB_ESCOLAS = [
    "ano_censo", "codigo_inep", "nome", "codigo_ibge", "municipio", "uf",
    "rede", "rede_codigo", "localizacao", "localizacao_codigo",
    "situacao", "situacao_codigo",
    *COLUNAS_CONTAGEM,
    *[f"infra_{item}" for item in COLUNAS_INFRAESTRUTURA],
]
COLUNAS_DB_IDEB_MUNICIPIO = [
    "etapa", "codigo_ibge", "municipio", "uf", "rede", "ano", "ideb",
    "indicador_rendimento", "nota_saeb_media",
]
COLUNAS_DB_IDEB_ESCOLA = [
    "etapa", "codigo_inep", "nome_escola", "codigo_ibge", "municipio",
    "uf", "rede", "ano", "ideb", "indicador_rendimento", "nota_saeb_media",
]

_ESQUEMA = """
CREATE TABLE metadados (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE escolas (
    ano_censo INTEGER NOT NULL,
    codigo_inep TEXT NOT NULL,
    nome TEXT, codigo_ibge TEXT NOT NULL, municipio TEXT, uf TEXT,
    rede TEXT, rede_codigo TEXT, localizacao TEXT, localizacao_codigo TEXT,
    situacao TEXT NOT NULL, situacao_codigo TEXT,
    {contagens},
    {infraestrutura},
    PRIMARY KEY (ano_censo, codigo_inep)
);
CREATE INDEX escolas_municipio ON escolas (ano_censo, codigo_ibge, situacao);
CREATE TABLE ideb_municipio (
    etapa TEXT NOT NULL, codigo_ibge TEXT NOT NULL, municipio TEXT,
    uf TEXT, rede TEXT NOT NULL, ano INTEGER NOT NULL, ideb REAL,
    indicador_rendimento REAL, nota_saeb_media REAL,
    PRIMARY KEY (etapa, codigo_ibge, rede, ano)
);
CREATE TABLE ideb_escola (
    etapa TEXT NOT NULL, codigo_inep TEXT NOT NULL, nome_escola TEXT,
    codigo_ibge TEXT NOT NULL, municipio TEXT, uf TEXT, rede TEXT,
    ano INTEGER NOT NULL, ideb REAL, indicador_rendimento REAL,
    nota_saeb_media REAL,
    PRIMARY KEY (etapa, codigo_inep, ano)
);
CREATE INDEX ideb_escola_municipio ON ideb_escola (codigo_ibge, etapa, ano);
""".format(
    contagens=", ".join(f"{campo} INTEGER" for campo in COLUNAS_CONTAGEM),
    infraestrutura=", ".join(
        f"infra_{item} INTEGER" for item in COLUNAS_INFRAESTRUTURA
    ),
)


def _inserir(
    conexao: sqlite3.Connection,
    tabela: str,
    colunas: list[str],
    registros: Iterable[dict[str, Any]],
) -> int:
    marcadores = ", ".join("?" for _ in colunas)
    total = 0
    lote: list[tuple[Any, ...]] = []
    for registro in registros:
        lote.append(tuple(registro.get(coluna) for coluna in colunas))
        if len(lote) >= 5000:
            conexao.executemany(
                f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({marcadores})",
                lote,
            )
            total += len(lote)
            lote = []
    if lote:
        conexao.executemany(
            f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({marcadores})",
            lote,
        )
        total += len(lote)
    return total


def _ler_anterior(destino: Path) -> dict[str, Any]:
    """Linhas e metadados da base anterior, para preservar o acumulado."""
    anterior: dict[str, Any] = {
        "escolas": [], "ideb_municipio": [], "ideb_escola": [], "metadados": {},
    }
    if not destino.is_file():
        return anterior
    try:
        conexao = sqlite3.connect(f"file:{destino}?mode=ro", uri=True)
        conexao.row_factory = sqlite3.Row
        try:
            for tabela, colunas in (
                ("escolas", COLUNAS_DB_ESCOLAS),
                ("ideb_municipio", COLUNAS_DB_IDEB_MUNICIPIO),
                ("ideb_escola", COLUNAS_DB_IDEB_ESCOLA),
            ):
                anterior[tabela] = [
                    dict(linha)
                    for linha in conexao.execute(
                        f"SELECT {', '.join(colunas)} FROM {tabela}"
                    )
                ]
            anterior["metadados"] = {
                chave: json.loads(valor)
                for chave, valor in conexao.execute(
                    "SELECT chave, valor FROM metadados"
                )
            }
        finally:
            conexao.close()
    except sqlite3.Error as erro:
        raise IngestaoError(
            f"Base anterior em {destino} ilegível ({erro}); use --recriar "
            "para gerar uma base nova sem preservar o acumulado."
        ) from erro
    return anterior


def publicar_base(
    destino: Path,
    *,
    escolas: list[dict[str, Any]] | None,
    ano_censo: int | None,
    ideb_municipio: list[dict[str, Any]] | None,
    ideb_escola: list[dict[str, Any]] | None,
    metadados: dict[str, Any],
    recriar: bool = False,
) -> dict[str, Any]:
    """Publica a base de forma atômica, preservando o acumulado.

    Escolas de anos de Censo diferentes do carregado agora são
    mantidas; o IDEB novo substitui o anterior (a série histórica vem
    inteira no arquivo), e parte não carregada nesta rodada
    (`None`) é preservada da base anterior. A troca é um
    `os.replace` no mesmo diretório: falha no meio não deixa base
    pela metade.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    anterior = (
        {"escolas": [], "ideb_municipio": [], "ideb_escola": [], "metadados": {}}
        if recriar
        else _ler_anterior(destino)
    )
    if escolas is None:
        escolas_finais = anterior["escolas"]
    else:
        preservadas = [
            escola
            for escola in anterior["escolas"]
            if escola.get("ano_censo") != ano_censo
        ]
        escolas_finais = preservadas + [
            {**escola, "ano_censo": ano_censo} for escola in escolas
        ]
    ideb_municipio_final = (
        anterior["ideb_municipio"] if ideb_municipio is None else ideb_municipio
    )
    ideb_escola_final = (
        anterior["ideb_escola"] if ideb_escola is None else ideb_escola
    )
    if not escolas_finais and not ideb_municipio_final and not ideb_escola_final:
        raise IngestaoError("Nada para publicar: nenhuma parte foi carregada.")

    metadados_finais = {**anterior["metadados"], **metadados}
    metadados_finais["gerada_em"] = _agora()
    metadados_finais["anos_censo"] = sorted(
        {escola["ano_censo"] for escola in escolas_finais}
    )
    metadados_finais["anos_ideb"] = sorted(
        {registro["ano"] for registro in ideb_municipio_final + ideb_escola_final}
    )

    descritor, temporario = tempfile.mkstemp(
        dir=destino.parent, prefix=destino.name + ".", suffix=".tmp"
    )
    os.close(descritor)
    caminho_temporario = Path(temporario)
    try:
        conexao = sqlite3.connect(caminho_temporario)
        try:
            conexao.executescript(_ESQUEMA)
            contagens = {
                "escolas": _inserir(
                    conexao, "escolas", COLUNAS_DB_ESCOLAS, escolas_finais
                ),
                "ideb_municipio": _inserir(
                    conexao,
                    "ideb_municipio",
                    COLUNAS_DB_IDEB_MUNICIPIO,
                    ideb_municipio_final,
                ),
                "ideb_escola": _inserir(
                    conexao, "ideb_escola", COLUNAS_DB_IDEB_ESCOLA, ideb_escola_final
                ),
            }
            conexao.executemany(
                "INSERT INTO metadados (chave, valor) VALUES (?, ?)",
                [
                    (chave, json.dumps(valor, ensure_ascii=False))
                    for chave, valor in metadados_finais.items()
                ],
            )
            conexao.commit()
        finally:
            conexao.close()
        os.replace(caminho_temporario, destino)
    except BaseException:
        caminho_temporario.unlink(missing_ok=True)
        raise
    return {"destino": str(destino), "registros": contagens,
            "metadados": metadados_finais}


def ler_metadados(destino: Path) -> dict[str, Any]:
    """Metadados da carga vigente (anos, contagens, descartes)."""
    if not destino.is_file():
        return {}
    try:
        conexao = sqlite3.connect(f"file:{destino}?mode=ro", uri=True)
        try:
            return {
                chave: json.loads(valor)
                for chave, valor in conexao.execute(
                    "SELECT chave, valor FROM metadados"
                )
            }
        finally:
            conexao.close()
    except sqlite3.Error:
        return {}


# ---------------------------------------------------------------- comando


def _baixar_primeiro_que_existir(
    urls: list[str], destino: Path, baixar: Any
) -> tuple[Path, str]:
    ultimo: IngestaoError | None = None
    for url in urls:
        try:
            return baixar(url, destino), url
        except IngestaoError as erro:
            ultimo = erro
            if "não encontrado" not in str(erro):
                raise
    raise ultimo or IngestaoError("Nenhuma URL candidata para baixar.")


def executar_ingestao(
    destino: Path = DESTINO_PADRAO,
    *,
    ano_censo: int | None = None,
    ano_ideb: int | None = None,
    cache_dir: Path | None = None,
    censo_zip: Path | None = None,
    ideb_dir: Path | None = None,
    sem_censo: bool = False,
    sem_ideb: bool = False,
    recriar: bool = False,
    baixar: Any = None,
) -> dict[str, Any]:
    """Baixa (ou lê do disco), valida e publica a base local.

    Sem ano informado, tenta a edição mais recente a partir do ano
    corrente e volta ano a ano até achar o arquivo oficial — o Censo
    de um ano sai no ano seguinte e o IDEB é bienal. Os ZIPs baixados
    ficam no diretório de cache para a próxima rodada não baixar tudo
    de novo; a base bruta nunca entra no repositório.
    """
    baixar = baixar or baixar_com_retomada
    cache = cache_dir or (destino.parent / "cache-inep")
    relatorio: dict[str, Any] = {"arquivos": {}}
    escolas = ideb_municipio = ideb_escola = None
    metadados: dict[str, Any] = {}

    if not sem_censo:
        if censo_zip is not None:
            caminho, url = Path(censo_zip), None
            if ano_censo is None:
                achado = re.search(r"(\d{4})", caminho.name)
                ano_censo = int(achado.group(1)) if achado else None
            if ano_censo is None:
                raise IngestaoError(
                    "Informe --ano-censo ao usar um ZIP local sem ano no nome."
                )
        else:
            ano_tentado = ano_censo or datetime.now().year
            while True:
                caminho = cache / f"microdados_censo_escolar_{ano_tentado}.zip"
                try:
                    caminho, url = _baixar_primeiro_que_existir(
                        [
                            URL_CENSO.format(ano=ano_tentado),
                            URL_CENSO_ALTERNATIVA.format(ano=ano_tentado),
                        ],
                        caminho,
                        baixar,
                    )
                    ano_censo = ano_tentado
                    break
                except IngestaoError:
                    if ano_censo is not None or ano_tentado <= 2023:
                        raise
                    ano_tentado -= 1
        escolas, relatorio_censo = ler_censo(caminho)
        relatorio["arquivos"]["censo"] = {
            "ano": ano_censo, "url": url, "arquivo": str(caminho),
            "bytes": caminho.stat().st_size, "md5": _md5(caminho),
            **relatorio_censo,
        }
        metadados["censo"] = relatorio["arquivos"]["censo"]

    if not sem_ideb:
        ideb_municipio, ideb_escola = [], []
        relatorios_ideb = []
        ano_tentado = ano_ideb or datetime.now().year
        if ano_ideb is None and ano_tentado % 2 == 0:
            ano_tentado -= 1  # IDEB é bienal, em anos ímpares
        while True:
            try:
                for etapa in ETAPAS_IDEB:
                    for nivel in ("escolas", "municipios"):
                        if ideb_dir is not None:
                            candidatos = sorted(
                                Path(ideb_dir).glob(
                                    f"divulgacao_*_{nivel}_{ano_tentado}.zip"
                                )
                            )
                            caminho = next(
                                (
                                    c for c in candidatos
                                    if any(
                                        trecho in c.name
                                        for trecho in _TRECHOS_ETAPA_IDEB[etapa]
                                    )
                                ),
                                None,
                            )
                            if caminho is None:
                                raise IngestaoError(
                                    f"Arquivo do IDEB não encontrado em "
                                    f"{ideb_dir}: etapa {etapa}, nível {nivel}, "
                                    f"ano {ano_tentado}."
                                )
                            url = None
                        else:
                            caminho = cache / (
                                f"divulgacao_{etapa}_{nivel}_{ano_tentado}.zip"
                            )
                            caminho, url = _baixar_primeiro_que_existir(
                                [
                                    URL_IDEB.format(
                                        etapa=trecho, nivel=nivel, ano=ano_tentado
                                    )
                                    for trecho in _TRECHOS_ETAPA_IDEB[etapa]
                                ],
                                caminho,
                                baixar,
                            )
                        registros, relatorio_arquivo = ler_ideb(
                            caminho, etapa, nivel
                        )
                        if nivel == "escolas":
                            ideb_escola.extend(registros)
                        else:
                            ideb_municipio.extend(registros)
                        relatorios_ideb.append(
                            {
                                "arquivo": str(caminho), "url": url,
                                "bytes": caminho.stat().st_size,
                                "md5": _md5(caminho),
                                **relatorio_arquivo,
                            }
                        )
                ano_ideb = ano_tentado
                break
            except IngestaoError:
                if ano_ideb is not None or ideb_dir is not None or ano_tentado <= 2021:
                    raise
                ideb_municipio, ideb_escola, relatorios_ideb = [], [], []
                ano_tentado -= 2
        relatorio["arquivos"]["ideb"] = {
            "ano": ano_ideb, "arquivos": relatorios_ideb,
        }
        metadados["ideb"] = relatorio["arquivos"]["ideb"]

    publicacao = publicar_base(
        destino,
        escolas=escolas,
        ano_censo=ano_censo,
        ideb_municipio=ideb_municipio,
        ideb_escola=ideb_escola,
        metadados=metadados,
        recriar=recriar,
    )
    relatorio.update(publicacao)
    return relatorio


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="escola-da-minha-cidade-atualizar",
        description=(
            "Baixa os arquivos oficiais do INEP (Censo Escolar e IDEB) e "
            "gera a base local de escolas e IDEB. O download é grande "
            "(Censo ~540 MB, IDEB ~270 MB na edição de 2025) e retomável."
        ),
    )
    parser.add_argument(
        "--destino",
        default=str(DESTINO_PADRAO),
        help="Arquivo SQLite da base tratada (padrão: dados/escolas.db).",
    )
    parser.add_argument("--ano-censo", type=int, default=None,
                        help="Ano do Censo Escolar (padrão: edição mais recente).")
    parser.add_argument("--ano-ideb", type=int, default=None,
                        help="Ano do IDEB (padrão: edição mais recente).")
    parser.add_argument("--cache-dir", default=None,
                        help="Diretório dos ZIPs baixados (padrão: cache-inep "
                             "ao lado da base).")
    parser.add_argument("--censo-zip", default=None,
                        help="ZIP do Censo já baixado, em vez de baixar.")
    parser.add_argument("--ideb-dir", default=None,
                        help="Diretório com os seis ZIPs do IDEB já baixados.")
    parser.add_argument("--sem-censo", action="store_true",
                        help="Carrega só o IDEB, preservando as escolas da base.")
    parser.add_argument("--sem-ideb", action="store_true",
                        help="Carrega só o Censo, preservando o IDEB da base.")
    parser.add_argument("--recriar", action="store_true",
                        help="Não preserva anos acumulados da base anterior.")
    args = parser.parse_args(argv)
    try:
        relatorio = executar_ingestao(
            Path(args.destino),
            ano_censo=args.ano_censo,
            ano_ideb=args.ano_ideb,
            cache_dir=Path(args.cache_dir) if args.cache_dir else None,
            censo_zip=Path(args.censo_zip) if args.censo_zip else None,
            ideb_dir=Path(args.ideb_dir) if args.ideb_dir else None,
            sem_censo=args.sem_censo,
            sem_ideb=args.sem_ideb,
            recriar=args.recriar,
        )
    except IngestaoError as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    print(json.dumps(relatorio, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
