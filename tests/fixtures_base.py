"""Arquivos-fixture no formato oficial, para testes sem internet.

Censo: ZIP com tabelas CSV agregadas por escola (latin-1, `;`), como a
edição de 2025. IDEB: ZIP com planilha .xlsx de formato largo, título
nas primeiras linhas, cabeçalho técnico na linha 10, `-` como faltante
e rodapé depois dos dados — como medido no spike.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from escola_da_minha_cidade_mcp.ingestao import (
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
      "IN_ACESSIBILIDADE_RAMPAS": "1", "IN_ACESSIBILIDADE_INEXISTENTE": "0"}),
    ("32000002", "ESCOLA ESTADUAL BETA", "3205309", "Vitória", "ES", "2", "1", "1",
     {"IN_BIBLIOTECA": "0", "IN_INTERNET": "", "IN_QUADRA_ESPORTES": "1",
      "IN_LABORATORIO_CIENCIAS": "1", "IN_ACESSIBILIDADE_INEXISTENTE": "1"}),
    ("32000003", "ESCOLA MUNICIPAL ALFA FILIAL", "3205309", "Vitória", "ES", "3", "2", "2",
     {}),
    ("32000004", "CRECHE MUNICIPAL GAMA", "3205002", "Serra", "ES", "3", "1", "1",
     {"IN_BIBLIOTECA": "1", "IN_INTERNET": "0"}),
]

MATRICULAS = {
    "32000001": {"QT_MAT_BAS": "500", "QT_MAT_INF_PRE": "100",
                 "QT_MAT_FUND_AI": "400"},
    "32000002": {"QT_MAT_BAS": "800", "QT_MAT_FUND_AF": "500",
                 "QT_MAT_MED": "300"},
    "32000004": {"QT_MAT_BAS": "120", "QT_MAT_INF_CRE": "120"},
}
DOCENTES = {"32000001": "25", "32000002": "40", "32000004": "10"}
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
                {codigo: {"QT_DOC_BAS": valor} for codigo, valor in DOCENTES.items()},
                ["QT_DOC_BAS"],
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


def gerar_base(diretorio: Path) -> Path:
    """Base local completa a partir das fixtures, pelo pipeline real."""
    censo = gerar_censo_zip(diretorio / "microdados_censo_escolar_2025_.zip")
    ideb = gerar_ideb_dir(diretorio / "ideb")
    destino = diretorio / "dados" / "escolas.db"
    executar_ingestao(
        destino, ano_censo=2025, ano_ideb=2025, censo_zip=censo, ideb_dir=ideb
    )
    return destino
