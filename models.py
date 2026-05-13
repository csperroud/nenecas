"""
Modelos de dados de uma PIMP.

Um PIMP estruturado é o resultado da extração: contém os dados normalizados
que serão consumidos pelas regras de negócio e pelo writer da planilha.

Mantemos os dataclasses simples e plain Python — sem pydantic — porque
queremos manter as dependências mínimas.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Optional


Incoterm = Literal["FOB", "CFR", "CIF"]


@dataclass
class Item:
    """Um SKU de pneu dentro de uma adição."""
    medida: str               # 'MEDIDA 400/55-22.5' -> '400/55-22.5'
    quantidade: int
    vucv_usd: float           # Valor unitário em USD (preço de tabela na DI)
    peso_kg: Optional[float] = None  # vem da Packing List, não da DI
    descricao_completa: str = ""     # descrição inteira para debug/auditoria

    @property
    def fob_usd(self) -> float:
        """FOB em USD = VUCV × quantidade. Usado pela planilha."""
        return self.vucv_usd * self.quantidade


@dataclass
class Adicao:
    """Uma adição da DI — agrupa itens com mesma NCM."""
    numero: int                          # 1, 2, 3...
    ncm: str
    incoterm: Incoterm
    vcmv_usd: float                      # VCMV total da adição
    peso_liquido_kg: float               # peso da adição (não por item)
    base_pis_cofins_brl: float           # base de cálculo PIS/COFINS
    itens: list[Item] = field(default_factory=list)


@dataclass
class DI:
    """Declaração de Importação — todas as info extraídas dela."""
    numero: str                          # '26/0623767-5'
    data_registro: date
    pimp: str                            # 'PIMP 2985'
    fatura: str
    fornecedor: str                      # nome do exportador
    incoterm: Incoterm                   # do conjunto (assumindo todos iguais)
    taxa_fob_usd: float                  # câmbio USD para FOB
    taxa_frete_usd: float                # câmbio USD para frete
    frete_intl_usd: float                # frete em ME (pode ser 0)
    seguro_usd: float                    # seguro em ME (pode ser 0)
    siscomex_brl: float
    cif_brl: float                       # CIF em BRL (= soma VCMV × câmbio)
    valor_aduaneiro_brl: float           # CIF + outros acréscimos (base PIS/COFINS)
    data_chegada_manaus: Optional[date] = None
    adicoes: list[Adicao] = field(default_factory=list)

    @property
    def todos_itens(self) -> list[Item]:
        """Achatamento — todos os itens em ordem (adição 1, depois adição 2…)."""
        out = []
        for ad in self.adicoes:
            out.extend(ad.itens)
        return out


@dataclass
class RPS:
    """Recibo de Prestação de Serviço — Chibatão."""
    armazenagem: float = 0.0
    handling: float = 0.0
    infraestrutura: float = 0.0
    isps_code: float = 0.0
    pesagem: float = 0.0
    seguro_carga: float = 0.0
    servico_administrativo: float = 0.0
    vistoria: float = 0.0
    outros: dict[str, float] = field(default_factory=dict)


@dataclass
class RelatorioDetalhadoLinha:
    """Uma linha do Relatório Detalhado — vamos filtrar pela consolidação."""
    di: str
    tributo: int
    sub_grupo: int
    valor_di_brl: float
    icms_declarado_brl: float
    aliquota_pct: float
    consolidacao: str   # 'S523', 'S524', 'F500'...


@dataclass
class BoletoInmetro:
    """Um boleto INMETRO por LI/adição. Anuência = soma dos valores."""
    li: str
    valor_brl: float


@dataclass
class TelaDebito:
    """Confirmação de pagamento Siscomex (validação cruzada)."""
    receita: int                # 7811 para Siscomex
    valor: float
    data: Optional[date] = None


@dataclass
class PIMPExtraida:
    """Bundle de tudo que foi extraído de uma pasta de PIMP."""
    di: DI
    rps: RPS
    relatorio: list[RelatorioDetalhadoLinha]
    tela_debito: Optional[TelaDebito] = None
    boletos: list[BoletoInmetro] = field(default_factory=list)
