"""
Writer: escreve os inputs da Capa no template .xlsx PRESERVANDO TODAS AS
FÓRMULAS.

Estratégia: abrimos o template com `openpyxl(data_only=False)`, isso mantém
as fórmulas intactas. Escrevemos apenas nas células de input (mapeadas em
`CELL_MAP`). Salvamos como novo arquivo.

Quando o Excel/LibreOffice abrir o arquivo, vai recalcular todas as
fórmulas a partir dos novos inputs.

Mapeamento de células (validado contra `CAPA_DE_CUSTO_S524_-_PIMP_2985.xlsx`):

  CABEÇALHO (linhas 8-12):
    B8    fornecedor
    D8    PIMP
    B9    fatura
    B12   nº DI
    D12   data DI
    B11   data entrada na loja (opcional — pode ficar em branco)

  CÂMBIO E ME (linhas 16-20):
    B16   taxa FOB USD
    E16   taxa frete USD
    B18   seguro USD
    B20   frete intl ME

  ITENS (colunas D..AO):
    Linha 24  pesos
    Linha 25  medidas
    Linha 27  FOB em ME
    Linha 35  quantidades

  DESPESAS (coluna C):
    C41   armazenagem
    C42   frete rodoviário (já é 800 fixo no template, mas reescrevemos)
    C43   siscomex
    C44   comissão (já é 500)
    C45   anuência LI
    C46   ICMS notificado

  BASES (coluna C):
    C67   base PIS/COFINS
    C68   base ICMS
"""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .rules import CapaInputs


# Coluna inicial dos itens (D = 4). Cada item ocupa uma coluna.
PRIMEIRA_COL_ITEM = 4


def escrever_capa(
    template_path: Path | str,
    saida_path: Path | str,
    inputs: CapaInputs,
    data_entrada_loja: str | None = None,    # 'DD/MM/YYYY'
) -> Path:
    """Abre o template, preenche os inputs, salva em `saida_path`."""
    template_path = Path(template_path)
    saida_path = Path(saida_path)

    wb = load_workbook(template_path, data_only=False)
    ws = wb["Custo"]

    # --- Cabeçalho ---
    ws["B8"] = inputs.fornecedor
    ws["D8"] = inputs.pimp
    ws["B9"] = inputs.fatura
    ws["B12"] = inputs.di_numero
    ws["D12"] = inputs.di_data
    if data_entrada_loja:
        ws["B11"] = data_entrada_loja

    # --- Câmbio e ME ---
    ws["B16"] = inputs.taxa_fob_usd
    ws["E16"] = inputs.taxa_frete_usd
    ws["B18"] = inputs.seguro_usd
    ws["B20"] = inputs.frete_intl_usd

    # --- Itens ---
    _escrever_linha_itens(ws, linha=24, valores=inputs.pesos_itens_kg)
    _escrever_linha_itens(ws, linha=25, valores=inputs.medidas)
    _escrever_linha_itens(ws, linha=27, valores=inputs.fob_itens_usd)
    _escrever_linha_itens(ws, linha=35, valores=inputs.quantidades)

    # --- Despesas aduaneiras ---
    ws["C41"] = inputs.armazenagem_brl
    ws["C42"] = inputs.frete_rodoviario_brl
    ws["C43"] = inputs.siscomex_brl
    ws["C44"] = inputs.comissao_despachante_brl
    ws["C45"] = inputs.anuencia_li_brl
    ws["C46"] = inputs.icms_notificado_brl

    # --- Bases ICMS / PIS-COFINS ---
    # IMPORTANTE: no template original, C67 é uma fórmula '=92980.57+49714.75'
    # com as bases por adição hardcoded. Substituímos pelo valor total
    # calculado pelas regras (que é equivalente — é a soma).
    ws["C67"] = inputs.base_pis_cofins_brl
    ws["C68"] = inputs.base_icms_brl

    wb.save(saida_path)
    return saida_path


def _escrever_linha_itens(ws, linha: int, valores: Sequence):
    """Escreve a sequência de valores na linha, começando na coluna D."""
    for i, v in enumerate(valores):
        col = get_column_letter(PRIMEIRA_COL_ITEM + i)
        ws[f"{col}{linha}"] = v
