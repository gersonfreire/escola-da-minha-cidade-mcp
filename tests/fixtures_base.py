"""Arquivos-fixture no formato oficial, para testes sem internet.

Censo: ZIP com tabelas CSV agregadas por escola (latin-1, `;`), como a
edição de 2025. IDEB: ZIP com planilha .xlsx de formato largo, título
nas primeiras linhas, cabeçalho técnico na linha 10, `-` como faltante
e rodapé depois dos dados — como medido no spike. Rendimento: ZIP no
formato técnico do arquivo real (aba única, cabeçalho NU_ANO_CENSO/
1_CAT_*, `--` como faltante, MD5 em .txt) e, para o formato
reproduzido, planilha .xlsx com uma aba por taxa e cabeçalho agrupado
mesclado.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from escola_da_minha_cidade_mcp.ingestao import (
    COLUNAS_CATEGORIA,
    COLUNAS_CONTAGEM,
    COLUNAS_ESCOLA,
    COLUNAS_INFRAESTRUTURA,
    executar_ingestao,
)

ESCOLAS = [
    # codigo, nome, ibge, municipio, uf, rede, localizacao, situacao, infra
    ("32000001", "ESCOLA MUNICIPAL ALFA", "3205309", "Vitória", "ES", "3", "1", "1",
     {"IN_BIBLIOTECA": "1", "IN_INTERNET": "1", "IN_BANDA_LARGA": "1",
      "IN_QUADRA_ESPORTES": "0", "IN_BANHEIRO_PNE": "1",
      "IN_ACESSIBILIDADE_RAMPAS": "1", "IN_ACESSIBILIDADE_INEXISTENTE": "0",
      "TP_AEE": "1", "IN_SALA_ATENDIMENTO_ESPECIAL": "1",
      "IN_ESPECIAL_EXCLUSIVA": "0", "IN_MATERIAL_PED_EDU_ESP": "1"}),
    ("32000002", "ESCOLA ESTADUAL BETA", "3205309", "Vitória", "ES", "2", "1", "1",
     {"IN_BIBLIOTECA": "0", "IN_INTERNET": "", "IN_QUADRA_ESPORTES": "1",
      "IN_LABORATORIO_CIENCIAS": "1", "IN_ACESSIBILIDADE_INEXISTENTE": "1",
      "TP_AEE": "0", "IN_SALA_ATENDIMENTO_ESPECIAL": "0",
      "IN_ESPECIAL_EXCLUSIVA": "1", "IN_MATERIAL_PED_EDU_ESP": "0"}),
    ("32000003", "ESCOLA MUNICIPAL ALFA FILIAL", "3205309", "Vitória", "ES", "3", "2", "2",
     {}),
    ("32000004", "CRECHE MUNICIPAL GAMA", "3205002", "Serra", "ES", "3", "1", "1",
     {"IN_BIBLIOTECA": "1", "IN_INTERNET": "0", "TP_AEE": "2",
      "IN_SALA_ATENDIMENTO_ESPECIAL": "1",
      "IN_ESPECIAL_EXCLUSIVA": "0"}),
]

MATRICULAS = {
    "32000001": {"QT_MAT_BAS": "500", "QT_MAT_INF_PRE": "100",
                 "QT_MAT_FUND_AI": "400",
                 "QT_MAT_ESP": "20", "QT_MAT_ESP_CC": "18",
                 "QT_MAT_ESP_CE": "2", "QT_MAT_ESP_INF_CRE": "0",
                 "QT_MAT_ESP_INF_PRE": "5", "QT_MAT_ESP_FUND_AI": "15",
                 "QT_MAT_ESP_FUND_AF": "0", "QT_MAT_ESP_MED": "0",
                 "QT_MAT_ESP_EJA": "0"},
    "32000002": {"QT_MAT_BAS": "800", "QT_MAT_FUND_AF": "500",
                 "QT_MAT_MED": "300",
                 "QT_MAT_ESP": "30", "QT_MAT_ESP_CC": "20",
                 "QT_MAT_ESP_CE": "10", "QT_MAT_ESP_INF_CRE": "0",
                 "QT_MAT_ESP_INF_PRE": "0", "QT_MAT_ESP_FUND_AI": "0",
                 "QT_MAT_ESP_FUND_AF": "18", "QT_MAT_ESP_MED": "12",
                 "QT_MAT_ESP_EJA": "0"},
    "32000004": {"QT_MAT_BAS": "120", "QT_MAT_INF_CRE": "120",
                 "QT_MAT_ESP": "6", "QT_MAT_ESP_CC": "6",
                 "QT_MAT_ESP_CE": "0", "QT_MAT_ESP_INF_CRE": "6",
                 "QT_MAT_ESP_INF_PRE": "0", "QT_MAT_ESP_FUND_AI": "0",
                 "QT_MAT_ESP_FUND_AF": "0", "QT_MAT_ESP_MED": "0",
                 "QT_MAT_ESP_EJA": "0"},
}
DOCENTES = {
    "32000001": {"QT_DOC_BAS": "25", "QT_DOC_ESP": "3",
                 "QT_DOC_ESP_CC": "2", "QT_DOC_ESP_CE": "1"},
    "32000002": {"QT_DOC_BAS": "40", "QT_DOC_ESP": "4",
                 "QT_DOC_ESP_CC": "3", "QT_DOC_ESP_CE": "1"},
    "32000004": {"QT_DOC_BAS": "10", "QT_DOC_ESP": "1",
                 "QT_DOC_ESP_CC": "1", "QT_DOC_ESP_CE": "0"},
}
TURMAS = {"32000001": "20", "32000002": "25", "32000004": "6"}


def _csv(colunas: list[str], linhas: list[dict[str, str]]) -> bytes:
    texto = [";".join(colunas)]
    for linha in linhas:
        texto.append(";".join(linha.get(coluna, "") for coluna in colunas))
    return ("\r\n".join(texto) + "\r\n").encode("latin-1")


def gerar_censo_zip(
    destino: Path,
    *,
    escolas: list[tuple] | None = None,
    omitir_colunas: set[str] | None = None,
) -> Path:
    omitir = omitir_colunas or set()
    escolas = ESCOLAS if escolas is None else escolas
    colunas_escola = [
        coluna
        for coluna in list(COLUNAS_ESCOLA.values())
        + list(COLUNAS_CATEGORIA.values())
        + list(COLUNAS_INFRAESTRUTURA.values())
        if coluna not in omitir
    ]
    linhas_escola = []
    for codigo, nome, ibge, municipio, uf, rede, localizacao, situacao, infra in escolas:
        linha = {
            "CO_ENTIDADE": codigo, "NO_ENTIDADE": nome, "CO_MUNICIPIO": ibge,
            "NO_MUNICIPIO": municipio, "SG_UF": uf, "TP_DEPENDENCIA": rede,
            "TP_LOCALIZACAO": localizacao, "TP_SITUACAO_FUNCIONAMENTO": situacao,
            **infra,
        }
        linhas_escola.append(linha)

    def tabela_contagem(valores: dict[str, dict[str, str]], colunas: list[str]):
        colunas = [c for c in colunas if c not in omitir]
        linhas = [
            {"CO_ENTIDADE": codigo, **contagens}
            for codigo, contagens in valores.items()
        ]
        return _csv(["CO_ENTIDADE", *colunas], linhas)

    with zipfile.ZipFile(destino, "w") as zf:
        base = "microdados_censo_escolar_2025_v2/dados"
        zf.writestr(f"{base}/Tabela_Escola_2025_V2.csv",
                    _csv(colunas_escola, linhas_escola))
        zf.writestr(
            f"{base}/Tabela_Matricula_2025_V2.csv",
            tabela_contagem(
                MATRICULAS,
                [c for c in COLUNAS_CONTAGEM.values() if c.startswith("QT_MAT")],
            ),
        )
        zf.writestr(
            f"{base}/Tabela_Docente_2025_V2.csv",
            tabela_contagem(
                DOCENTES,
                [c for c in COLUNAS_CONTAGEM.values() if c.startswith("QT_DOC")],
            ),
        )
        zf.writestr(
            f"{base}/Tabela_Turma_2025_V2.csv",
            tabela_contagem(
                {codigo: {"QT_TUR_BAS": valor} for codigo, valor in TURMAS.items()},
                ["QT_TUR_BAS"],
            ),
        )
        zf.writestr(f"{base}/Tabela_Gestor_Escolar_2025_V2.csv",
                    _csv(["CO_ENTIDADE", "QT_GESTOR"], [{"CO_ENTIDADE": "32000001",
                                                         "QT_GESTOR": "1"}]))
    return destino


def _xlsx(linhas: list[list]) -> bytes:
    """Planilha .xlsx mínima: textos compartilhados e números."""
    textos: list[str] = []
    indice_texto: dict[str, int] = {}

    def referencia(coluna: int, linha: int) -> str:
        letras = ""
        numero = coluna + 1
        while numero:
            numero, resto = divmod(numero - 1, 26)
            letras = chr(ord("A") + resto) + letras
        return f"{letras}{linha}"

    linhas_xml = []
    for numero_linha, linha in enumerate(linhas, start=1):
        celulas = []
        for coluna, valor in enumerate(linha):
            if valor is None:
                continue
            ref = referencia(coluna, numero_linha)
            if isinstance(valor, str):
                if valor not in indice_texto:
                    indice_texto[valor] = len(textos)
                    textos.append(valor)
                celulas.append(f'<c r="{ref}" t="s"><v>{indice_texto[valor]}</v></c>')
            else:
                celulas.append(f'<c r="{ref}"><v>{valor}</v></c>')
        linhas_xml.append(f'<row r="{numero_linha}">{"".join(celulas)}</row>')
    compartilhados = "".join(
        f"<si><t>{escape(texto)}</t></si>" for texto in textos
    )
    partes = {
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="IDEB" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet1.xml"/></Relationships>'
        ),
        "xl/sharedStrings.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"{compartilhados}</sst>"
        ),
        "xl/worksheets/sheet1.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"<sheetData>{''.join(linhas_xml)}</sheetData></worksheet>"
        ),
    }
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for nome, conteudo in partes.items():
            zf.writestr(nome, conteudo)
    return buffer.getvalue()


def _planilha_ideb(cabecalho: list[str], linhas: list[list]) -> bytes:
    titulo = [["IDEB — resultados"], [], [], [], [], [], [], [], []]
    rodape = [["Fonte: INEP"], ["Nota: valores ausentes aparecem como -"]]
    return _xlsx([*titulo, cabecalho, *linhas, *rodape])


def gerar_ideb_dir(diretorio: Path, *, ano: int = 2025) -> Path:
    diretorio.mkdir(parents=True, exist_ok=True)
    cabecalho_municipios = [
        "SG_UF", "CO_MUNICIPIO", "NO_MUNICIPIO", "REDE",
        "VL_OBSERVADO_2019", "VL_OBSERVADO_2021", "VL_OBSERVADO_2023",
        "VL_OBSERVADO_2025", "VL_INDICADOR_REND_2025", "VL_NOTA_MEDIA_2025",
    ]
    municipios = {
        "anos_iniciais": [
            ["ES", 3205309, "Vitória", "Municipal", 6.0, "-", 6.2, 6.5, 0.95, 6.8],
            ["ES", 3205309, "Vitória", "Estadual", 5.5, 5.6, "-", 5.9, 0.9, 6.5],
            ["ES", 3205309, "Vitória", "Pública", 5.9, 6.0, 6.1, 6.4, 0.94, 6.7],
            ["ES", 3205002, "Serra", "Municipal", 5.8, 5.9, 6.0, 6.1, 0.93, 6.5],
        ],
        "anos_finais": [
            ["ES", 3205309, "Vitória", "Estadual", 5.0, 5.1, 5.2, 5.4, 0.88, 6.1],
            ["ES", 3205309, "Vitória", "Pública", 5.0, 5.1, 5.2, 5.4, 0.88, 6.1],
        ],
        "ensino_medio": [
            ["ES", 3205309, "Vitória", "Estadual", "-", 4.2, 4.4, 4.6, 0.8, 5.7],
        ],
    }
    cabecalho_escolas = [
        "SG_UF", "CO_MUNICIPIO", "NO_MUNICIPIO", "ID_ESCOLA", "NO_ESCOLA",
        "VL_OBSERVADO_2023", "VL_OBSERVADO_2025",
    ]
    escolas = {
        "anos_iniciais": [
            ["ES", 3205309, "Vitória", 32000001, "ESCOLA MUNICIPAL ALFA", 6.4, 6.8],
            ["ES", 3205002, "Serra", 32000004, "CRECHE MUNICIPAL GAMA", "-", "-"],
        ],
        "anos_finais": [
            ["ES", 3205309, "Vitória", 32000002, "ESCOLA ESTADUAL BETA", 5.3, "-"],
        ],
        "ensino_medio": [
            ["ES", 3205309, "Vitória", 32000002, "ESCOLA ESTADUAL BETA", 4.5, 4.7],
        ],
    }
    for etapa in ("anos_iniciais", "anos_finais", "ensino_medio"):
        for nivel, cabecalho, linhas in (
            ("municipios", cabecalho_municipios, municipios[etapa]),
            ("escolas", cabecalho_escolas, escolas[etapa]),
        ):
            caminho = diretorio / f"divulgacao_{etapa}_{nivel}_{ano}.zip"
            with zipfile.ZipFile(caminho, "w") as zf:
                zf.writestr(
                    f"divulgacao_{etapa}_{nivel}_{ano}.xlsx",
                    _planilha_ideb(cabecalho, linhas),
                )
                zf.writestr(
                    f"divulgacao_{etapa}_{nivel}_{ano}.ods", b"nao lido"
                )
    return diretorio


def _xlsx_abas(abas: list[tuple[str, list[list], list[str]]]) -> bytes:
    """Planilha .xlsx com várias abas e células mescladas (fixture)."""
    textos: list[str] = []
    indice_texto: dict[str, int] = {}

    def referencia(coluna: int, linha: int) -> str:
        letras = ""
        numero = coluna + 1
        while numero:
            numero, resto = divmod(numero - 1, 26)
            letras = chr(ord("A") + resto) + letras
        return f"{letras}{linha}"

    partes: dict[str, str] = {}
    folhas = []
    relacoes = []
    for numero_aba, (nome, linhas, mesclagens) in enumerate(abas, start=1):
        linhas_xml = []
        for numero_linha, linha in enumerate(linhas, start=1):
            celulas = []
            for coluna, valor in enumerate(linha):
                if valor is None:
                    continue
                ref = referencia(coluna, numero_linha)
                if isinstance(valor, str):
                    if valor not in indice_texto:
                        indice_texto[valor] = len(textos)
                        textos.append(valor)
                    celulas.append(
                        f'<c r="{ref}" t="s"><v>{indice_texto[valor]}</v></c>'
                    )
                else:
                    celulas.append(f'<c r="{ref}"><v>{valor}</v></c>')
            linhas_xml.append(
                f'<row r="{numero_linha}">{"".join(celulas)}</row>'
            )
        mescladas = ""
        if mesclagens:
            itens = "".join(
                f'<mergeCell ref="{ref}"/>' for ref in mesclagens
            )
            mescladas = f'<mergeCells count="{len(mesclagens)}">{itens}</mergeCells>'
        partes[f"xl/worksheets/sheet{numero_aba}.xml"] = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"<sheetData>{''.join(linhas_xml)}</sheetData>{mescladas}</worksheet>"
        )
        folhas.append(
            f'<sheet name="{escape(nome)}" sheetId="{numero_aba}" '
            f'r:id="rId{numero_aba}"/>'
        )
        relacoes.append(
            f'<Relationship Id="rId{numero_aba}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{numero_aba}.xml"/>'
        )
    compartilhados = "".join(
        f"<si><t>{escape(texto)}</t></si>" for texto in textos
    )
    partes["xl/workbook.xml"] = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{''.join(folhas)}</sheets></workbook>"
    )
    partes["xl/_rels/workbook.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{''.join(relacoes)}</Relationships>"
    )
    partes["xl/sharedStrings.xml"] = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"{compartilhados}</sst>"
    )
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for nome, conteudo in partes.items():
            zf.writestr(nome, conteudo)
    return buffer.getvalue()


# Vitória/ES e Serra/ES, localização Total e Urbana (a Urbana é
# descartada na ingestão), redes total/municipal/estadual/pública.
# Valores: (anos_iniciais, anos_finais, ensino_medio_total).
_RENDIMENTO = {
    "Taxa de Aprovação": {
        ("3205309", "Vitória", "Total", "Total"): (97.0, 93.0, 88.0),
        ("3205309", "Vitória", "Urbana", "Total"): (97.0, 93.0, 88.0),
        ("3205309", "Vitória", "Total", "Municipal"): (98.0, "--", "--"),
        ("3205309", "Vitória", "Total", "Estadual"): ("--", 92.0, 87.0),
        ("3205309", "Vitória", "Total", "Pública"): (97.5, 92.5, 87.5),
        ("3205002", "Serra", "Total", "Municipal"): (96.0, 90.0, "--"),
    },
    "Taxa de Reprovação": {
        ("3205309", "Vitória", "Total", "Total"): (2.0, 5.0, 8.0),
        ("3205309", "Vitória", "Urbana", "Total"): (2.0, 5.0, 8.0),
        ("3205309", "Vitória", "Total", "Municipal"): (1.5, "--", "--"),
        ("3205309", "Vitória", "Total", "Estadual"): ("--", 6.0, 9.0),
        ("3205309", "Vitória", "Total", "Pública"): (1.8, 5.5, 8.5),
        ("3205002", "Serra", "Total", "Municipal"): (3.0, 7.0, "--"),
    },
    "Taxa de Abandono": {
        ("3205309", "Vitória", "Total", "Total"): (1.0, 2.0, 4.0),
        ("3205309", "Vitória", "Urbana", "Total"): (1.0, 2.0, 4.0),
        ("3205309", "Vitória", "Total", "Municipal"): (0.5, "--", "--"),
        ("3205309", "Vitória", "Total", "Estadual"): ("--", 2.0, 4.0),
        ("3205309", "Vitória", "Total", "Pública"): (0.7, 2.0, 4.0),
        ("3205002", "Serra", "Total", "Municipal"): (1.0, 3.0, "--"),
    },
    "Taxa de Não Resposta": {
        ("3205309", "Vitória", "Total", "Total"): (0.4, 0.6, 1.2),
        ("3205309", "Vitória", "Urbana", "Total"): (0.4, 0.6, 1.2),
        ("3205309", "Vitória", "Total", "Municipal"): (0.2, "--", "--"),
        ("3205309", "Vitória", "Total", "Estadual"): ("--", 0.8, 1.5),
        ("3205309", "Vitória", "Total", "Pública"): (0.3, 0.7, 1.3),
        ("3205002", "Serra", "Total", "Municipal"): (0.5, 0.9, "--"),
    },
}


def gerar_rendimento_xlsx(
    destino: Path, *, ano: int = 2024, omitir_abas: set[str] | None = None
) -> Path:
    omitir = omitir_abas or set()
    abas = []
    for nome_aba, valores in _RENDIMENTO.items():
        if nome_aba in omitir:
            continue
        titulo = [
            [f"Taxas de Rendimento Escolar por município - {ano}"],
            [
                "Taxas de Rendimento Escolar (Aprovação, Reprovação e "
                "Abandono), segundo a Localização e a Dependência "
                "Administrativa, nos Níveis de Ensino Fundamental e "
                f"Médio por série, segundo os municípios - {ano}"
            ],
            [nome_aba],
            [],
        ]
        # Cabeçalho agrupado: grupo na linha 5 (mesclado), etapa na 6,
        # identificação também na 6.
        grupo = [None] * 7 + ["Ensino Fundamental de 8 e 9 anos"] + [None] * 3 + [
            "Ensino Médio"
        ] + [None] * 2
        cabecalho = [
            "Ano", "Região", "UF", "Código do Município",
            "Nome do Município", "Localização", "Dependência Administrativa",
            "Total", "Anos Iniciais", "Anos Finais", "1º Ano",
            "Total", "1ª série", "Não Seriado",
        ]
        linhas = [*titulo, grupo, cabecalho]
        for (ibge, municipio, localizacao, rede), taxas in valores.items():
            iniciais, finais, medio = taxas
            linhas.append(
                [
                    ano, "Sudeste", "ES", int(ibge), municipio,
                    localizacao, rede,
                    "--", iniciais, finais, "--", medio, "--", "--",
                ]
            )
        linhas.append(["Fonte - INEP"])
        abas.append((nome_aba, linhas, ["H5:K5", "L5:N5"]))
    destino.write_bytes(_xlsx_abas(abas))
    return destino


def gerar_rendimento_tecnico_zip(
    destino: Path, *, ano: int = 2025, omitir_colunas: set[str] | None = None
) -> Path:
    """ZIP das taxas no formato técnico do arquivo real do INEP.

    Aba única com título, cabeçalho de apresentação agrupado e
    cabeçalho técnico (NU_ANO_CENSO ... 1/2/3_CAT_*), localização
    Total/Urbana, `--` como faltante, rodapé de fonte e o MD5 da
    planilha em `md5_tx_rend_municipios_<ano>.txt`, como na edição de
    2025 medida em docs/validacao-taxas-rendimento.md.
    """
    import hashlib

    omitir = omitir_colunas or set()
    cabecalho = [
        "NU_ANO_CENSO", "NO_REGIAO", "SG_UF", "CO_MUNICIPIO",
        "NO_MUNICIPIO", "NO_CATEGORIA", "NO_DEPENDENCIA",
        "1_CAT_FUN", "1_CAT_FUN_AI", "1_CAT_FUN_AF", "1_CAT_MED",
        "2_CAT_FUN", "2_CAT_FUN_AI", "2_CAT_FUN_AF", "2_CAT_MED",
        "3_CAT_FUN", "3_CAT_FUN_AI", "3_CAT_FUN_AF", "3_CAT_MED",
    ]
    # (ibge, município, localização, dependência, aprovação AI/AF/MED,
    # reprovação, abandono)
    dados = [
        (3205309, "Vitória", "Total", "Total",
         (99.4, 97.8, 98.2), (0.5, 1.8, 1.5), (0.1, 0.4, 0.3)),
        (3205309, "Vitória", "Urbana", "Total",
         (99.4, 97.8, 98.2), (0.5, 1.8, 1.5), (0.1, 0.4, 0.3)),
        (3205309, "Vitória", "Total", "Municipal",
         (99.2, 97.1, "--"), (0.6, 2.2, "--"), (0.2, 0.7, "--")),
        (3205002, "Serra", "Total", "Municipal",
         (98.0, 95.0, "--"), (1.5, 4.0, "--"), (0.5, 1.0, "--")),
    ]
    linhas = [
        [f"Taxas de Rendimento Escolar por município - {ano}"],
        ["Taxa de Aprovação"],
        cabecalho,
    ]
    for ibge, municipio, localizacao, rede, aprov, reprov, aband in dados:
        linhas.append(
            [ano, "Sudeste", "ES", ibge, municipio, localizacao, rede,
             "--", *aprov, "--", *reprov, "--", *aband]
        )
    linhas.append(["Fonte: INEP/Censo Escolar da Educação Básica."])
    if omitir:
        posicoes = [i for i, nome in enumerate(cabecalho) if nome in omitir]
        linhas = [
            [valor for i, valor in enumerate(linha) if i not in posicoes]
            if len(linha) == len(cabecalho) else linha
            for linha in linhas
        ]
    planilha = _xlsx(linhas)
    nome_planilha = f"tx_rend_municipios_{ano}.xlsx"
    md5 = hashlib.md5(planilha).hexdigest().upper()
    with zipfile.ZipFile(destino, "w") as zf:
        base = f"tx_rend_municipios_{ano}"
        zf.writestr(f"{base}/{nome_planilha}", planilha)
        zf.writestr(f"{base}/tx_rend_municipios_{ano}.ods", b"nao lido")
        zf.writestr(
            f"{base}/md5_tx_rend_municipios_{ano}.txt",
            f"{md5} *{nome_planilha}\n",
        )
    return destino


def gerar_base(diretorio: Path) -> Path:
    """Base local completa a partir das fixtures, pelo pipeline real."""
    censo = gerar_censo_zip(diretorio / "microdados_censo_escolar_2025_.zip")
    ideb = gerar_ideb_dir(diretorio / "ideb")
    rendimento = gerar_rendimento_xlsx(
        diretorio / "taxas_rendimento_municipios_2024.xlsx"
    )
    destino = diretorio / "dados" / "escolas.db"
    executar_ingestao(
        destino, ano_censo=2025, ano_ideb=2025, censo_zip=censo,
        ideb_dir=ideb, rendimento_arquivo=rendimento,
    )
    return destino
