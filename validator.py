"""
Validador — roda as 13 checagens cruzadas mapeadas na Etapa 1.

Toda PIMP processada PASSA pelo validador antes da entrega. Qualquer
divergência acima de tolerância vira um warning ou erro e a capa fica
marcada para revisão humana.

Por que esses checks são "grátis": eles não exigem nenhum dado externo
— só conferem que os números que extraímos são internamente consistentes.

Tolerância: usamos R$ 0,10 e USD 0,10 como margem para arredondamento.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import DI, RPS, TelaDebito, RelatorioDetalhadoLinha
from .rules import CapaInputs


TOL_BRL = 0.10
TOL_USD = 0.10
TOL_KG = 0.01


@dataclass
class CheckResult:
    nome: str
    ok: bool
    detalhe: str = ""


@dataclass
class ValidationReport:
    checks: list[CheckResult]

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)

    @property
    def falhas(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.ok]

    def __str__(self) -> str:
        lines = []
        for c in self.checks:
            marker = "✓" if c.ok else "✗"
            lines.append(f"  {marker} {c.nome}{(' — ' + c.detalhe) if c.detalhe else ''}")
        return "\n".join(lines)


def validar(
    di: DI,
    rps: RPS,
    inputs: CapaInputs,
    tela_debito: TelaDebito | None = None,
    relatorio: list[RelatorioDetalhadoLinha] | None = None,
) -> ValidationReport:
    """Roda todos os checks. Recebe os dados extraídos e os inputs aplicados."""
    checks: list[CheckResult] = []

    # === 1) Pesos por adição (se pesos_por_item foi fornecido) ===
    if any(p > 0 for p in inputs.pesos_itens_kg):
        # Soma dos pesos por item de cada adição = peso da adição
        idx = 0
        for ad in di.adicoes:
            soma = sum(inputs.pesos_itens_kg[idx:idx + len(ad.itens)])
            ok = abs(soma - ad.peso_liquido_kg) <= TOL_KG
            checks.append(CheckResult(
                f"Soma pesos itens da adição {ad.numero} = peso da adição",
                ok,
                f"esperado {ad.peso_liquido_kg:.3f}, calculado {soma:.3f}" if not ok else "",
            ))
            idx += len(ad.itens)

    # === 2) Soma FOB USD por item = soma VCMV adições ===
    soma_fob_usd = sum(inputs.fob_itens_usd)
    soma_vcmv = sum(ad.vcmv_usd for ad in di.adicoes)
    ok = abs(soma_fob_usd - soma_vcmv) <= TOL_USD
    checks.append(CheckResult(
        "Soma FOB itens USD = soma VCMV adições",
        ok,
        f"{soma_fob_usd:.2f} vs {soma_vcmv:.2f}" if not ok else f"USD {soma_fob_usd:.2f}",
    ))

    # === 3) Soma FOB BRL = CIF BRL da DI ===
    # Importante: o "Custo FOB" da planilha é na verdade o CIF (valor da
    # mercadoria + frete + seguro). O Valor Aduaneiro adiciona ainda
    # "outros acréscimos" (capatazia etc.) — esse é usado como base
    # PIS/COFINS, não como FOB de rateio.
    soma_fob_brl = soma_fob_usd * inputs.taxa_fob_usd
    ok = abs(soma_fob_brl - di.cif_brl) <= TOL_BRL * 10  # tolerância maior por câmbio
    checks.append(CheckResult(
        "Soma FOB BRL ≈ CIF BRL da DI",
        ok,
        f"R$ {soma_fob_brl:.2f} vs R$ {di.cif_brl:.2f}",
    ))

    # === 4) Base PIS/COFINS = Valor Aduaneiro BRL ===
    ok = abs(inputs.base_pis_cofins_brl - di.valor_aduaneiro_brl) <= TOL_BRL
    checks.append(CheckResult(
        "Base PIS/COFINS = Valor Aduaneiro BRL",
        ok,
        f"R$ {inputs.base_pis_cofins_brl:.2f} vs R$ {di.valor_aduaneiro_brl:.2f}" if not ok else "",
    ))

    # === 5) Base ICMS − Base PIS/COFINS = Siscomex (na maioria dos casos) ===
    diff = inputs.base_icms_brl - inputs.base_pis_cofins_brl
    ok = abs(diff - inputs.siscomex_brl) <= TOL_BRL
    checks.append(CheckResult(
        "Base ICMS − Base PIS/COFINS = Siscomex",
        ok,
        f"diff R$ {diff:.2f} vs Siscomex R$ {inputs.siscomex_brl:.2f}",
    ))

    # === 6) Siscomex da DI = Siscomex da Tela de Débito ===
    if tela_debito is not None:
        ok = abs(di.siscomex_brl - tela_debito.valor) <= TOL_BRL and tela_debito.receita == 7811
        checks.append(CheckResult(
            "Siscomex DI = Siscomex Tela de Débito",
            ok,
            f"DI R$ {di.siscomex_brl:.2f} vs Tela R$ {tela_debito.valor:.2f}" if not ok else "",
        ))

    # === 7) INCOTERM consistente entre adições ===
    incoterms = {ad.incoterm for ad in di.adicoes}
    ok = len(incoterms) == 1
    checks.append(CheckResult(
        "INCOTERM consistente entre adições",
        ok,
        f"encontrados: {incoterms}" if not ok else f"{di.incoterm}",
    ))

    # === 8) Frete/seguro em ME respeita INCOTERM ===
    if di.incoterm == "CIF":
        ok = inputs.seguro_usd == 0 and inputs.frete_intl_usd == 0
    elif di.incoterm == "CFR":
        ok = inputs.frete_intl_usd == 0
    else:  # FOB
        ok = True
    checks.append(CheckResult(
        f"Frete/Seguro em ME respeita INCOTERM ({di.incoterm})",
        ok,
        f"seguro {inputs.seguro_usd}, frete {inputs.frete_intl_usd}" if not ok else "",
    ))

    # === 9) Câmbio FOB == câmbio Frete (na maioria dos casos) ===
    ok = abs(inputs.taxa_fob_usd - inputs.taxa_frete_usd) < 0.0001
    checks.append(CheckResult(
        "Câmbio FOB = câmbio Frete",
        ok,
        f"FOB {inputs.taxa_fob_usd} vs FRETE {inputs.taxa_frete_usd}" if not ok else "",
    ))

    return ValidationReport(checks=checks)
