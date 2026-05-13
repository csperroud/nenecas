"""
Classifica cada PDF de uma pasta de PIMP em um dos 5 tipos:
  - DI
  - Relatório Detalhado
  - RPS
  - Tela de Débito
  - Boleto INMETRO

Estratégia: tenta primeiro pelo nome do arquivo (rápido). Se ambíguo,
faz um peek no texto do PDF.
"""
from __future__ import annotations

import re
from enum import Enum
from pathlib import Path

import pdfplumber


class DocType(str, Enum):
    DI = "di"
    RELATORIO_DETALHADO = "relatorio_detalhado"
    RPS = "rps"
    TELA_DEBITO = "tela_debito"
    BOLETO_INMETRO = "boleto_inmetro"
    DESCONHECIDO = "desconhecido"


# Padrões no nome de arquivo (case-insensitive)
_NAME_RULES = [
    (re.compile(r"\bDI[\s_.-]", re.I), DocType.DI),
    (re.compile(r"declarac", re.I), DocType.DI),
    (re.compile(r"relat[oó]rio", re.I), DocType.RELATORIO_DETALHADO),
    (re.compile(r"(?:^|[^A-Za-z])RPS(?:[^A-Za-z]|$)", re.I), DocType.RPS),
    (re.compile(r"tela[_\s.-]?de[_\s.-]?d[eé]bito", re.I), DocType.TELA_DEBITO),
    (re.compile(r"d[eé]bito", re.I), DocType.TELA_DEBITO),
    (re.compile(r"boleto", re.I), DocType.BOLETO_INMETRO),
    (re.compile(r"inmetro", re.I), DocType.BOLETO_INMETRO),
    (re.compile(r"\bLI[\s_.-]", re.I), DocType.BOLETO_INMETRO),
]


# Assinaturas no conteúdo (para arquivos com nome ambíguo)
_CONTENT_RULES = [
    ("EXTRATO DA DECLARAÇãO DE IMPORTAÇãO", DocType.DI),
    ("EXTRATO DA DECLARAÇÃO DE IMPORTAÇÃO", DocType.DI),
    ("Relatório Detalhado de DI", DocType.RELATORIO_DETALHADO),
    ("DECLARAÇÃO DE PRESTAÇÃO DE SERVIÇOS", DocType.RPS),
    ("CHIBATÃO NAVEGAÇÃO", DocType.RPS),
    ("Dados do Transporte", DocType.TELA_DEBITO),
    ("Débito em Conta", DocType.TELA_DEBITO),
    ("INMETRO", DocType.BOLETO_INMETRO),
]


def classify(pdf_path: Path | str) -> DocType:
    pdf_path = Path(pdf_path)
    nome = pdf_path.name
    for rx, tipo in _NAME_RULES:
        if rx.search(nome):
            return tipo

    # Fallback: olha o conteúdo
    try:
        with pdfplumber.open(pdf_path) as pdf:
            first = pdf.pages[0]
            text = (first.extract_text() or "")[:2000]
    except Exception:
        return DocType.DESCONHECIDO

    for marker, tipo in _CONTENT_RULES:
        if marker in text:
            return tipo

    return DocType.DESCONHECIDO


def classify_folder(folder: Path | str) -> dict[DocType, list[Path]]:
    """Classifica todos os PDFs da pasta. Retorna dict tipo -> lista de paths."""
    folder = Path(folder)
    out: dict[DocType, list[Path]] = {t: [] for t in DocType}
    for pdf in sorted(folder.glob("*.pdf")):
        tipo = classify(pdf)
        out[tipo].append(pdf)
    return out
