"""
Utilitários de parsing: números brasileiros, datas e normalização de texto.

Documentos brasileiros usam vírgula como separador decimal e ponto como
separador de milhar ("1.568,80"). Isso quebra `float()` direto. Centralizamos
o parsing aqui para o resto do código tratar tudo como números limpos.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Optional


# ---------- Números ----------

_NUM_BR = re.compile(r"[-+]?\d{1,3}(?:\.\d{3})*(?:,\d+)?|[-+]?\d+(?:,\d+)?")


def parse_number_br(text: str) -> float:
    """
    Converte '1.568,80' -> 1568.80, '192,79' -> 192.79, '8.511,34700' -> 8511.347.
    Aceita também números já no formato US ('1568.80').
    Levanta ValueError se não conseguir extrair um número.
    """
    if text is None:
        raise ValueError("texto vazio")
    t = text.strip()
    if not t:
        raise ValueError("texto vazio")

    # Caso já esteja em formato americano sem milhar (ex: '4.9886')
    # Heurística: se tem '.' e NÃO tem ',', e a parte depois do último '.'
    # tem mais que 2 dígitos OU não tem grupos de 3, é decimal US.
    if "," not in t and "." in t:
        # provavelmente '4.9886' ou '141930.66' — US format
        return float(t)

    # Formato BR padrão: remove pontos de milhar, troca vírgula por ponto
    t = t.replace(".", "").replace(",", ".")
    return float(t)


def find_number_br(text: str) -> Optional[float]:
    """Encontra o primeiro número BR no texto e retorna como float, ou None."""
    m = _NUM_BR.search(text or "")
    if not m:
        return None
    try:
        return parse_number_br(m.group(0))
    except ValueError:
        return None


# ---------- Datas ----------

_DATE_BR = re.compile(r"(\d{2})/(\d{2})/(\d{4})")


def parse_date_br(text: str) -> Optional[date]:
    """Extrai a primeira data DD/MM/YYYY do texto."""
    m = _DATE_BR.search(text or "")
    if not m:
        return None
    d, mo, y = m.groups()
    try:
        return date(int(y), int(mo), int(d))
    except ValueError:
        return None


# ---------- Texto ----------

def normalize_whitespace(text: str) -> str:
    """Colapsa whitespace múltiplo em um único espaço. Útil antes de regex."""
    return re.sub(r"\s+", " ", text or "").strip()


def clean_lines(text: str) -> list[str]:
    """Quebra em linhas, tira whitespace e descarta linhas vazias."""
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
