"""Resolução de município para código IBGE, sem rede.

A lista `municipios.json` (5.571 municípios, da API de localidades do
IBGE, mesma base dos projetos irmãos) acompanha o pacote. O Censo Escolar
já traz o código IBGE do município (`CO_MUNICIPIO`); esta lista serve
para resolver o nome da cidade que a pessoa pede, com ou sem acento, e
para devolver candidatos quando o nome se repete em várias UFs — nunca
escolher um município no escuro.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_ARQUIVO = Path(__file__).with_name("municipios.json")

UFS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
}


def normalizar_nome(nome: str) -> str:
    """Caixa alta, sem acentos nem pontuação, espaços simples."""
    decomposto = unicodedata.normalize("NFKD", nome or "")
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    sem_pontuacao = re.sub(r"['’]", "", sem_acento)
    sem_pontuacao = re.sub(r"[^A-Za-z0-9]+", " ", sem_pontuacao)
    return re.sub(r"\s+", " ", sem_pontuacao).strip().upper()


@dataclass(frozen=True)
class Municipio:
    codigo_ibge: str
    nome: str
    uf: str


@lru_cache(maxsize=1)
def _municipios() -> tuple[Municipio, ...]:
    dados = json.loads(_ARQUIVO.read_text(encoding="utf-8"))
    return tuple(
        Municipio(codigo_ibge=item["codigo_ibge"], nome=item["nome"], uf=item["uf"])
        for item in dados["municipios"]
    )


def municipio_por_codigo(codigo_ibge: str) -> Municipio | None:
    """Município do IBGE pelo código de 7 dígitos, ou None."""
    codigo = re.sub(r"\D", "", codigo_ibge or "")
    for municipio in _municipios():
        if municipio.codigo_ibge == codigo:
            return municipio
    return None


def candidatos_por_nome(nome: str, uf: str | None = None) -> list[Municipio]:
    """Municípios do IBGE com este nome (com ou sem acento), opcionalmente na UF.

    Nome repetido em várias UFs devolve todos os candidatos: quem chama
    pede a UF em vez de escolher um município no escuro.
    """
    normalizado = normalizar_nome(nome)
    uf_norm = (uf or "").strip().upper() or None
    exatos = [
        m
        for m in _municipios()
        if normalizar_nome(m.nome) == normalizado
        and (uf_norm is None or m.uf == uf_norm)
    ]
    if exatos:
        return sorted(exatos, key=lambda m: (m.uf, m.nome))
    sem_espacos = normalizado.replace(" ", "")
    encontrados = [
        m
        for m in _municipios()
        if normalizar_nome(m.nome).replace(" ", "") == sem_espacos
        and (uf_norm is None or m.uf == uf_norm)
    ]
    return sorted(encontrados, key=lambda m: (m.uf, m.nome))
