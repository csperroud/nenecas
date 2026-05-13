"""
Regras de negócio da Capa de Custo.

Todas as regras citadas no briefing e descobertas durante o mapeamento da
PIMP 2985 estão isoladas aqui — sem código de parsing, sem código de IO.
Mudança de regra muda só esse arquivo.

Regras implementadas:

  R1. INCOTERM:
      - FOB: frete e seguro entram normalmente na planilha (vêm da DI).
      - CFR: frete já está no VCMV -> zerar campo de frete; seguro normal.
      - CIF: frete E seguro já estão no VCMV -> zerar AMBOS.
      O briefing fala só de frete, mas seguro segue a mesma lógica para CIF.

  R2. ARMAZENAGEM (RPS):
      Soma das taxas portuárias, com desconto de 9,25% APENAS na linha
      de armazenagem. As demais somam cheio.

  R3. VALORES FIXOS:
      - Frete Rodoviário: R$ 800,00 por PIMP.
      - Comissão Despachante: R$ 500,00 por PIMP.

  R4. ICMS NOTIFICADO:
      Filtra o Relatório Detalhado pela DI E pela consolidação alvo da
      capa (S524, S523, F500…). A consolidação é parâmetro de entrada
      — o nome do arquivo da capa traz essa info (CAPA_DE_CUSTO_S524_-_...).

  R5. ANUÊNCIA LI:
      Soma dos valores de todos os boletos INMETRO. Se não houver
      boletos, fica 0 (caso típico de pneus agrícolas/industriais).

  R6. BASE PIS/COFINS:
      Soma das bases por adição da DI. Validada contra o Valor
      Aduaneiro BRL — devem ser iguais.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import DI, RPS, RelatorioDetalhadoLinha, BoletoInmetro, Incoterm


# --- Constantes ---

DESCONTO_ARMAZENAGEM = 0.0925   # 9,25%
FRETE_RODOVIARIO_FIXO = 800.0
COMISSAO_DESPACHANTE_FIXA = 500.0


# --- Resultado das regras ---

@dataclass
class CapaInputs:
    """Estrutura que será escrita na planilha (após aplicar todas as regras)."""
    # Cabeçalho
    fornecedor: str
    pimp: str
    fatura: str
    di_numero: str
    di_data: str        # "DD/MM/YYYY"

    # Câmbio e ME
    taxa_fob_usd: float
    taxa_frete_usd: float
    seguro_usd: float           # 0 se CIF
    frete_intl_usd: float       # 0 se CIF ou CFR

    # Itens (cada um vira uma coluna na planilha — D, E, F, ...)
    medidas: list[str]
    quantidades: list[int]
    fob_itens_usd: list[float]
    pesos_itens_kg: list[float]   # pode ser lista de zeros se não disponível

    # Despesas aduaneiras
    armazenagem_brl: float
    frete_rodoviario_brl: float
    siscomex_brl: float
    comissao_despachante_brl: float
    anuencia_li_brl: float
    icms_notificado_brl: float

    # Bases
    base_pis_cofins_brl: float
    base_icms_brl: float


def aplicar_regras(
    di: DI,
    rps: RPS,
    relatorio: list[RelatorioDetalhadoLinha],
    boletos: list[BoletoInmetro],
    consolidacao_alvo: str,
    pesos_por_item: list[float] | None = None,
) -> CapaInputs:
    """
    Aplica todas as regras e retorna o struct pronto para o writer.

    Args:
      di:                Modelo da DI extraído.
      rps:               Modelo do RPS extraído (somado se vier em 2 arquivos).
      relatorio:         Todas as linhas do Relatório Detalhado.
      boletos:           Lista de boletos INMETRO (pode ser vazia).
      consolidacao_alvo: 'S524', 'S523', 'F500'… — qual capa estamos preenchendo.
      pesos_por_item:    Opcional. Se None, lista de zeros. Esses pesos vêm
                         de fonte externa (Packing List); não estão na DI.
    """
    # --- R1: INCOTERM ---
    seguro_usd, frete_intl_usd = _aplicar_incoterm(
        di.incoterm, di.seguro_usd, di.frete_intl_usd,
    )

    # --- R2: ARMAZENAGEM ---
    armazenagem_brl = _calcular_armazenagem(rps)

    # --- R4: ICMS NOTIFICADO ---
    linha = _achar_linha_consolidacao(relatorio, di.numero, consolidacao_alvo)
    icms_notif = linha.icms_declarado_brl
    base_icms = linha.valor_di_brl

    # --- R5: ANUÊNCIA LI ---
    anuencia_li = sum(b.valor_brl for b in boletos)

    # --- R6: BASE PIS/COFINS ---
    base_pc = sum(ad.base_pis_cofins_brl for ad in di.adicoes)

    # Itens
    itens = di.todos_itens
    medidas = [it.medida for it in itens]
    quantidades = [it.quantidade for it in itens]
    fob_itens_usd = [it.fob_usd for it in itens]

    if pesos_por_item is None:
        pesos = [0.0] * len(itens)
    else:
        if len(pesos_por_item) != len(itens):
            raise ValueError(
                f"pesos_por_item tem {len(pesos_por_item)} valores, "
                f"esperado {len(itens)}"
            )
        pesos = pesos_por_item

    return CapaInputs(
        fornecedor=di.fornecedor,
        pimp=di.pimp,
        fatura=di.fatura,
        di_numero=di.numero,
        di_data=di.data_registro.strftime("%d/%m/%Y"),
        taxa_fob_usd=di.taxa_fob_usd,
        taxa_frete_usd=di.taxa_frete_usd,
        seguro_usd=seguro_usd,
        frete_intl_usd=frete_intl_usd,
        medidas=medidas,
        quantidades=quantidades,
        fob_itens_usd=fob_itens_usd,
        pesos_itens_kg=pesos,
        armazenagem_brl=armazenagem_brl,
        frete_rodoviario_brl=FRETE_RODOVIARIO_FIXO,
        siscomex_brl=di.siscomex_brl,
        comissao_despachante_brl=COMISSAO_DESPACHANTE_FIXA,
        anuencia_li_brl=anuencia_li,
        icms_notificado_brl=icms_notif,
        base_pis_cofins_brl=base_pc,
        base_icms_brl=base_icms,
    )


# --- Implementação das regras ---

def _aplicar_incoterm(incoterm: Incoterm, seguro_usd: float, frete_usd: float) -> tuple[float, float]:
    """R1: zera seguro/frete em ME conforme INCOTERM."""
    if incoterm == "FOB":
        return seguro_usd, frete_usd
    if incoterm == "CFR":
        return seguro_usd, 0.0           # só frete zerado
    if incoterm == "CIF":
        return 0.0, 0.0                  # ambos zerados
    raise ValueError(f"INCOTERM desconhecido: {incoterm}")


def _calcular_armazenagem(rps: RPS) -> float:
    """R2: ARMAZENAGEM × (1 − 9,25%) + demais linhas SEM desconto."""
    armz_com_desconto = rps.armazenagem * (1 - DESCONTO_ARMAZENAGEM)
    outros = (rps.handling + rps.infraestrutura + rps.isps_code +
              rps.pesagem + rps.seguro_carga + rps.servico_administrativo +
              rps.vistoria + sum(rps.outros.values()))
    return armz_com_desconto + outros


def _achar_linha_consolidacao(
    relatorio: list[RelatorioDetalhadoLinha],
    di_numero: str,
    consolidacao: str,
) -> RelatorioDetalhadoLinha:
    """R4: filtra Relatório Detalhado por DI + consolidação."""
    candidatos = [
        l for l in relatorio
        if l.di == di_numero and l.consolidacao == consolidacao
    ]
    if len(candidatos) == 0:
        raise ValueError(
            f"Nenhuma linha do Relatório Detalhado para DI {di_numero} "
            f"e consolidação {consolidacao}. "
            f"Consolidações disponíveis para essa DI: "
            f"{sorted({l.consolidacao for l in relatorio if l.di == di_numero})}"
        )
    if len(candidatos) > 1:
        raise ValueError(
            f"Múltiplas linhas para DI {di_numero} / {consolidacao} — "
            f"esperado exatamente 1."
        )
    return candidatos[0]
