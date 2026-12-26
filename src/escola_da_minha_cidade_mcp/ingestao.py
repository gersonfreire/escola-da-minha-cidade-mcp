"""Comando de atualização da base local (pipeline de ingestão).

Ainda não implementado: é o item 1 do ROADMAP. O desenho, medido no spike
de validação da fonte (docs/validacao-fonte-inep.md), é baixar os arquivos
oficiais do Censo Escolar e do IDEB com retomada e nova tentativa, validar
o schema de cada arquivo abortando a carga inteira em caso de divergência,
contar descartes por motivo e publicar o SQLite de forma atômica,
preservando os anos já acumulados. Só agregados por escola/município;
microdados de aluno nunca são baixados.
"""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="escola-da-minha-cidade-atualizar",
        description="Baixa os arquivos do INEP e gera a base local de escolas e IDEB.",
    )
    parser.add_argument(
        "--destino",
        default="dados/escolas.db",
        help="Arquivo SQLite da base tratada (padrão: dados/escolas.db).",
    )
    parser.parse_args(argv)
    print(
        "O pipeline de ingestão ainda não entrou (ROADMAP, item 1). "
        "O spike de validação da fonte está em docs/validacao-fonte-inep.md.",
        file=sys.stderr,
    )
    raise SystemExit(2)


if __name__ == "__main__":
    main()
