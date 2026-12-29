"""Testes offline de pressão por vagas e caminho do aluno (#5 e #6).

Base das fixtures (Vitória/ES e Serra/ES) acrescida de escolas
sintéticas: rede municipal pressionada, escola folgada, rede privada
sem turmas/docentes declarados (denominador ausente), cidade do mesmo
porte (Vila Velha/ES) e um ano anterior do Censo acumulado.
"""

from __future__ import annotations

import sqlite3

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import consultas, server


def _inserir_escola(conexao, **campos):
    colunas = [
        linha[1] for linha in conexao.execute("PRAGMA table_info(escolas)")
    ]
    registro = {coluna: None for coluna in colunas}
    registro.update(
        {
            "ano_censo": 2025,
            "codigo_ibge": "3205309",
            "municipio": "Vitória",
            "uf": "ES",
            "localizacao": "urbana",
            "localizacao_codigo": "1",
            "situacao": "em_atividade",
            "situacao_codigo": "1",
        }
    )
    registro.update(campos)
    marcadores = ", ".join("?" for _ in colunas)
    conexao.execute(
        f"INSERT INTO escolas ({', '.join(colunas)}) VALUES ({marcadores})",
        [registro[coluna] for coluna in colunas],
    )


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    caminho = gerar_base(tmp_path_factory.mktemp("base-pressao-caminho"))
    conexao = sqlite3.connect(caminho)
    try:
        _inserir_escola(
            conexao,
            codigo_inep="32000010",
            nome="ESCOLA MUNICIPAL PRESSIONADA",
            rede="municipal",
            rede_codigo="3",
            matriculas_total=900,
            matriculas_anos_iniciais=900,
            docentes=15,
            turmas=10,
            infra_biblioteca=0,
            infra_internet=1,
            infra_quadra_esportes=0,
            infra_agua_potavel=1,
        )
        _inserir_escola(
            conexao,
            codigo_inep="32000011",
            nome="ESCOLA MUNICIPAL FOLGADA",
            rede="municipal",
            rede_codigo="3",
            matriculas_total=100,
            matriculas_anos_iniciais=100,
            docentes=20,
            turmas=10,
            infra_biblioteca=1,
            infra_internet=1,
        )
        # Denominador ausente: matrículas declaradas, turmas e
        # docentes sem informação.
        _inserir_escola(
            conexao,
            codigo_inep="32000012",
            nome="ESCOLA PRIVADA SEM DECLARACAO",
            rede="privada",
            rede_codigo="4",
            matriculas_total=200,
            matriculas_ensino_medio=200,
        )
        # Cidade do mesmo porte na base: 2.000 matrículas declaradas.
        _inserir_escola(
            conexao,
            codigo_inep="32000020",
            nome="ESCOLA ESTADUAL VILA VELHA",
            codigo_ibge="3205200",
            municipio="Vila Velha",
            rede="estadual",
            rede_codigo="2",
            matriculas_total=2000,
            matriculas_anos_iniciais=1000,
            matriculas_anos_finais=600,
            matriculas_ensino_medio=400,
            docentes=100,
            turmas=80,
        )
        # Ano anterior acumulado, para a evolução entre anos.
        _inserir_escola(
            conexao,
            ano_censo=2024,
            codigo_inep="32000001",
            nome="ESCOLA MUNICIPAL ALFA",
            rede="municipal",
            rede_codigo="3",
            matriculas_total=500,
            matriculas_anos_iniciais=400,
            docentes=25,
            turmas=25,
        )
        conexao.commit()
    finally:
        conexao.close()
    return caminho


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    server._respostas_por_sessao.clear()
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_BASE", raising=False)
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA", raising=False)
    yield
    server._respostas_por_sessao.clear()


def _linha(linhas, **criterios):
    return next(
        linha
        for linha in linhas
        if all(linha.get(chave) == valor for chave, valor in criterios.items())
    )


# ---------------------------------------------------------------- pressão (#5)


def test_pressao_rede_pressionada_e_folgada(base):
    resposta = consultas.pressao_por_vagas_cidade(
        "Vitória", "ES", caminho_base=base
    )
    assert "erro" not in resposta
    assert resposta["ano_censo"] == 2025
    assert resposta["total_escolas_em_atividade"] == 5
    cidade = resposta["resumo_cidade"]
    # Razão pareada: só as 4 escolas com matrículas e turmas declaradas.
    assert cidade["alunos_por_turma"] == 35.38
    assert cidade["matriculas_no_calculo_turmas"] == 2300
    assert cidade["turmas_no_calculo"] == 65
    assert cidade["escolas_fora_do_calculo_turmas"] == 1
    assert cidade["alunos_por_docente"] == 23.0
    assert cidade["tamanho_mediano_escola"] == 500
    assert cidade["escolas_acima_da_mediana_da_cidade"] == 2
    assert cidade["denominador_acima_da_mediana"] == 5
    assert cidade["percentual_acima_da_mediana_da_cidade"] == 40.0
    concentracao = cidade["concentracao_decil_superior"]
    assert concentracao["escolas_no_decil"] == 1
    assert concentracao["percentual_das_matriculas"] == 36.0
    assert concentracao["denominador_matriculas_declaradas"] == 2500

    municipal = _linha(resposta["por_rede"], rede="municipal")
    assert municipal["alunos_por_turma"] == 37.5
    assert municipal["percentual_acima_da_mediana_da_cidade"] == 33.3
    assert municipal["denominador_acima_da_mediana"] == 3
    estadual = _linha(resposta["por_rede"], rede="estadual")
    assert estadual["alunos_por_turma"] == 32.0
    # Ordem neutra por rede, sem ranking.
    assert [linha["rede"] for linha in resposta["por_rede"]] == [
        "estadual",
        "municipal",
        "privada",
    ]
    diferenca = _linha(
        resposta["diferencas_entre_redes"],
        rede="municipal",
        indicador="alunos_por_turma",
    )
    assert diferenca["comparavel"] is True
    assert diferenca["diferenca"] == 2.12
    assert diferenca["ano_censo"] == 2025


def test_pressao_denominador_ausente_recusa_razao_e_diferenca(base):
    resposta = consultas.pressao_por_vagas_cidade(
        "Vitória", "ES", caminho_base=base
    )
    privada = _linha(resposta["por_rede"], rede="privada")
    assert "alunos_por_turma" not in privada
    assert "alunos_por_docente" not in privada
    assert "motivo_sem_alunos_por_turma" in privada
    assert privada["escolas_fora_do_calculo_turmas"] == 1
    diferenca = _linha(
        resposta["diferencas_entre_redes"],
        rede="privada",
        indicador="alunos_por_turma",
    )
    assert diferenca["comparavel"] is False
    assert "diferenca" not in diferenca
    assert "motivo_recusa" in diferenca


def test_pressao_etapa_e_rede_com_denominadores(base):
    resposta = consultas.pressao_por_vagas_cidade(
        "Vitória", "ES", etapa="anos_iniciais", caminho_base=base
    )
    assert {linha["etapa"] for linha in resposta["por_etapa_e_rede"]} == {
        "anos_iniciais"
    }
    municipal = _linha(
        resposta["por_etapa_e_rede"], etapa="anos_iniciais", rede="municipal"
    )
    assert municipal["matriculas_etapa"] == 1400
    assert municipal["escolas_que_oferecem"] == 3
    assert municipal["denominador_escolas"] == 3
    assert municipal["participacao_matriculas_etapa_cidade_percentual"] == 100.0
    assert municipal["denominador_matriculas_etapa_cidade"] == 1400
    # Turmas não são por etapa: o limite vai declarado, sem razão inventada.
    assert any("não por etapa" in alerta for alerta in resposta["alertas"])
    assert any("vaga livre" in alerta for alerta in resposta["alertas"])


def test_pressao_infraestrutura_do_grupo_pressionado(base):
    resposta = consultas.pressao_por_vagas_cidade(
        "Vitória", "ES", caminho_base=base
    )
    grupo = resposta["infraestrutura_grupo_mais_pressionado"]
    assert grupo["mediana_alunos_por_turma_cidade"] == 28.5
    assert grupo["percentil_75_alunos_por_turma_cidade"] == 32.0
    assert grupo["escolas_no_grupo"] == 1
    assert grupo["escolas_sem_razao_calculavel"] == 1
    biblioteca = _linha(grupo["itens"], item="biblioteca")
    assert biblioteca["escolas_com"] == 0
    assert biblioteca["denominador"] == 1
    assert biblioteca["percentual"] == 0.0
    internet = _linha(grupo["itens"], item="internet")
    assert internet["sem_informacao"] == 0
    assert internet["denominador"] == 1
    assert internet["percentual"] == 100.0
    # Nenhuma escola nomeada na resposta.
    assert "PRESSIONADA" not in str(resposta)


def test_pressao_evolucao_entre_anos_acumulados(base):
    resposta = consultas.pressao_por_vagas_cidade(
        "Vitória", "ES", caminho_base=base
    )
    evolucao = resposta["evolucao_entre_anos"]
    assert evolucao["disponivel"] is True
    assert [linha["ano_censo"] for linha in evolucao["serie"]] == [2024, 2025]
    assert evolucao["serie"][0]["alunos_por_turma"] == 20.0
    # Serra não tem escola em 2024 nesta base: o ano sai vazio e
    # declarado, sem razão inventada.
    serra = consultas.pressao_por_vagas_cidade("Serra", "ES", caminho_base=base)
    serie_serra = serra["evolucao_entre_anos"]["serie"]
    assert serie_serra[0]["ano_censo"] == 2024
    assert serie_serra[0]["escolas_em_atividade"] == 0
    assert "alunos_por_turma" not in serie_serra[0]


def test_pressao_evolucao_indisponivel_com_um_ano_so(tmp_path):
    (tmp_path / "um-ano").mkdir()
    base_um_ano = gerar_base(tmp_path / "um-ano")
    resposta = consultas.pressao_por_vagas_cidade(
        "Vitória", "ES", caminho_base=base_um_ano
    )
    assert resposta["evolucao_entre_anos"]["disponivel"] is False
    assert "motivo" in resposta["evolucao_entre_anos"]
    assert resposta["evolucao_entre_anos"]["serie"] == []


def test_pressao_fonte_cruzamento_e_exportacao(base, monkeypatch):
    resposta = consultas.pressao_por_vagas_cidade(
        "Vitória", "ES", caminho_base=base
    )
    assert resposta["fonte"]["ano_censo"] == 2025
    assert resposta["fonte"]["amostra"] == 5
    assert "pareada" in resposta["fonte"]["metodo"]
    assert resposta["cruzamento_sugerido"]["identificador"]["valor"] == "3205309"

    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", str(base))
    markdown = server.pressao_por_vagas_cidade(
        "Vitória", "ES", formato="markdown"
    )
    assert markdown["conteudo"].startswith(
        "# Escola da Minha Cidade — pressão por vagas"
    )
    assert "Fonte oficial: INEP" in markdown["conteudo"]
    assert "vaga livre" in markdown["conteudo"]
    csv_saida = server.pressao_por_vagas_cidade("Vitória", "ES", formato="csv")
    assert csv_saida["conteudo"].splitlines()[0].startswith("# Fonte oficial")
    assert "secao," in csv_saida["conteudo"]


# ---------------------------------------------------------------- caminho (#6)


def test_caminho_funil_por_etapa_e_rede(base):
    resposta = consultas.caminho_do_aluno_cidade(
        "Vitória", "ES", caminho_base=base
    )
    assert "erro" not in resposta
    assert resposta["ano_censo"] == 2025
    iniciais = _linha(
        resposta["funil_por_etapa_e_rede"], etapa="anos_iniciais", rede="total"
    )
    assert iniciais["matriculas"] == 1400
    assert iniciais["escolas_que_oferecem"] == 3
    assert iniciais["denominador_escolas"] == 5
    finais = _linha(
        resposta["funil_por_etapa_e_rede"], etapa="anos_finais", rede="estadual"
    )
    assert finais["matriculas"] == 500
    assert finais["participacao_matriculas_etapa_cidade_percentual"] == 100.0
    medio_privada = _linha(
        resposta["funil_por_etapa_e_rede"], etapa="ensino_medio", rede="privada"
    )
    assert medio_privada["matriculas"] == 200
    assert medio_privada["denominador_matriculas_etapa_cidade"] == 500
    creche = _linha(
        resposta["funil_por_etapa_e_rede"], etapa="creche", rede="total"
    )
    assert creche["matriculas"] == 0
    assert creche["escolas_que_oferecem"] == 0


def test_caminho_transicoes_razao_e_continuidade(base):
    resposta = consultas.caminho_do_aluno_cidade(
        "Vitória", "ES", caminho_base=base
    )
    aperto = _linha(
        resposta["transicoes"],
        de_etapa="anos_iniciais",
        para_etapa="anos_finais",
        rede="total",
    )
    assert aperto["razao_bruta_destino_origem"] == 0.357
    assert aperto["razao_ajustada_duracao"] == 0.446
    assert aperto["escolas_oferecem_origem"] == 3
    assert aperto["escolas_oferecem_ambas"] == 0
    assert aperto["percentual_escolas_origem_com_destino"] == 0.0
    assert aperto["denominador_escolas_origem"] == 3
    medio = _linha(
        resposta["transicoes"],
        de_etapa="anos_finais",
        para_etapa="ensino_medio",
        rede="total",
    )
    assert medio["razao_ajustada_duracao"] == 1.333
    assert medio["percentual_escolas_origem_com_destino"] == 100.0
    assert resposta["ponto_de_maior_aperto"]["de_etapa"] == "anos_iniciais"
    assert resposta["ponto_de_maior_aperto"]["para_etapa"] == "anos_finais"
    # Continuidade na mesma rede: municipal não oferece anos finais.
    municipal = _linha(
        resposta["transicoes"],
        de_etapa="anos_iniciais",
        para_etapa="anos_finais",
        rede="municipal",
    )
    assert municipal["matriculas_destino"] == 0
    assert municipal["participacao_rede_matriculas_destino_cidade_percentual"] == 0.0
    assert any("coorte" in alerta for alerta in resposta["alertas"])


def test_caminho_ideb_e_rendimento_com_cobertura(base):
    resposta = consultas.caminho_do_aluno_cidade(
        "Vitória", "ES", caminho_base=base
    )
    assert resposta["ano_ideb"] == 2025
    assert resposta["ano_rendimento"] == 2024
    ideb_municipal = _linha(
        resposta["ideb_no_caminho"]["por_etapa_e_rede"],
        etapa="anos_iniciais",
        rede="municipal",
    )
    assert ideb_municipal["ideb"] == 6.5
    assert ideb_municipal["ano_ideb"] == 2025
    assert ideb_municipal["escolas_com_ideb_divulgado"] == 1
    assert ideb_municipal["escolas_no_arquivo_ideb"] == 1
    taxas = resposta["rendimento_no_caminho"]["taxas"]
    municipal = _linha(taxas, etapa="anos_iniciais", rede="municipal")
    assert municipal["taxa_aprovacao"] == 98.0
    assert "denominador" in resposta["rendimento_no_caminho"]
    assert "parcial" not in resposta
    assert any("Anos diferentes" in alerta for alerta in resposta["alertas"])


def test_caminho_mesmo_porte_sem_ranking(base):
    resposta = consultas.caminho_do_aluno_cidade(
        "Vitória", "ES", caminho_base=base
    )
    porte = resposta["comparacao_mesmo_porte"]
    assert porte["disponivel"] is True
    assert porte["total_cidades_na_faixa_na_base"] == 1
    assert [cidade["nome"] for cidade in porte["cidades"]] == ["Vila Velha"]
    assert porte["cidades"][0]["razao_porte_vs_cidade"] == 0.8
    mediana = _linha(
        porte["medianas_transicoes"],
        de_etapa="anos_iniciais",
        para_etapa="anos_finais",
    )
    assert mediana["mediana_razao_ajustada_faixa"] == 0.75
    assert mediana["cidades_no_calculo"] == 1
    assert mediana["diferenca_cidade_vs_mediana"] == -0.304
    # Serra está fora da faixa de porte de Vitória e não entra.
    assert "Serra" not in [cidade["nome"] for cidade in porte["cidades"]]


def test_caminho_fonte_cruzamento_e_exportacao(base, monkeypatch):
    resposta = consultas.caminho_do_aluno_cidade(
        "Vitória", "ES", caminho_base=base
    )
    assert resposta["fonte"]["ano_censo"] == 2025
    assert resposta["fonte"]["ano_ideb"] == 2025
    assert resposta["fonte"]["ano_rendimento"] == 2024
    assert resposta["cruzamento_sugerido"]["identificador"]["valor"] == "3205309"

    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", str(base))
    markdown = server.caminho_do_aluno_cidade(
        "Vitória", "ES", formato="markdown"
    )
    assert markdown["conteudo"].startswith(
        "# Escola da Minha Cidade — caminho do aluno"
    )
    assert "Fonte oficial: INEP" in markdown["conteudo"]
    assert "3205309" in markdown["conteudo"]
    csv_saida = server.caminho_do_aluno_cidade("Vitória", "ES", formato="csv")
    assert "secao," in csv_saida["conteudo"]
    assert "funil" in csv_saida["conteudo"].lower()


def test_pressao_e_caminho_sem_base_e_cidade_invalida(tmp_path):
    sem_base = tmp_path / "nao-existe.db"
    for funcao in (
        consultas.pressao_por_vagas_cidade,
        consultas.caminho_do_aluno_cidade,
    ):
        resposta = funcao("Vitória", "ES", caminho_base=sem_base)
        assert "erro" in resposta
        assert "fonte" in resposta
        invalida = funcao("Cidade Que Nao Existe", "ES", caminho_base=sem_base)
        assert "erro" in invalida
        assert "fonte" in invalida
