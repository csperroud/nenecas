"""
CLI da Codexa Capa de Custo.

Uso:
    python main.py <pasta_pimp> <template.xlsx> <saida.xlsx> [--consolidacao S524] [--pesos pesos.json]

Exemplo:
    python main.py ./pimp_2985/ ./template.xlsx ./capa_2985.xlsx --consolidacao S524

Argumentos:
    pasta_pimp:     pasta contendo os PDFs (DI, Relatório, RPS, Tela de Débito, Boletos)
    template.xlsx:  template da Capa de Custo (vazio, com fórmulas)
    saida.xlsx:     onde salvar a capa preenchida

Opções:
    --consolidacao  Código da consolidação tributária da capa (S524, S523, F500…).
                    Se omitido, tenta inferir do nome do arquivo da saída.
    --pesos         JSON com lista de pesos por item (fonte externa: packing list).
                    Se omitido, pesos ficam zerados.
    --adapter       Qual OCR adapter usar: 'mock' (default, dev), 'tesseract', 'llm'.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from codexa.classifier import classify_folder, DocType
from codexa.models import RPS
from codexa.ocr_adapter import MockAdapter, TesseractAdapter, LLMVisionAdapter
from codexa.parsers.di import parse_di
from codexa.parsers.relatorio_detalhado import parse_relatorio_detalhado
from codexa.parsers.rps import parse_rps
from codexa.parsers.tela_debito import parse_tela_debito
from codexa.parsers.boletos_inmetro import parse_boletos_inmetro
from codexa.rules import aplicar_regras
from codexa.validator import validar
from codexa.writer import escrever_capa


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pasta_pimp", type=Path)
    parser.add_argument("template", type=Path)
    parser.add_argument("saida", type=Path)
    parser.add_argument("--consolidacao", default=None)
    parser.add_argument("--pesos", type=Path, default=None,
                        help="JSON com lista de pesos por item")
    parser.add_argument("--adapter", choices=["mock", "tesseract", "llm"], default="mock")
    parser.add_argument("--data-entrada-loja", default=None,
                        help="Data de entrada na loja (DD/MM/YYYY)")
    args = parser.parse_args(argv)

    # ---- 1) Classificar PDFs da pasta ----
    print(f"📂 Classificando PDFs em {args.pasta_pimp}...")
    docs = classify_folder(args.pasta_pimp)
    for tipo, paths in docs.items():
        if paths:
            print(f"   {tipo.value}: {[p.name for p in paths]}")

    if not docs[DocType.DI]:
        print("❌ Erro: nenhuma DI encontrada na pasta.", file=sys.stderr)
        return 1
    if not docs[DocType.RELATORIO_DETALHADO]:
        print("⚠️  Aviso: nenhum Relatório Detalhado — ICMS notificado não será preenchido.")

    # ---- 2) Adapter ----
    if args.adapter == "mock":
        adapter = MockAdapter()
    elif args.adapter == "tesseract":
        adapter = TesseractAdapter()
    else:
        adapter = LLMVisionAdapter()

    # ---- 3) Inferir consolidação ----
    consolidacao = args.consolidacao
    if not consolidacao:
        # Tenta extrair do nome do arquivo da saída (CAPA_DE_CUSTO_S524_-...)
        m = re.search(r"\b([A-Z]\d{3})\b", args.saida.name)
        if m:
            consolidacao = m.group(1)
            print(f"   Consolidação inferida do nome da saída: {consolidacao}")
        else:
            print("❌ Erro: --consolidacao não fornecida e não consegui inferir.", file=sys.stderr)
            return 1

    # ---- 4) Parsear cada documento ----
    print("\n🔍 Extraindo dados...")
    di = parse_di(docs[DocType.DI][0])
    print(f"   DI {di.numero} | {di.pimp} | INCOTERM {di.incoterm} | {len(di.todos_itens)} itens")

    relatorio = []
    if docs[DocType.RELATORIO_DETALHADO]:
        relatorio = parse_relatorio_detalhado(docs[DocType.RELATORIO_DETALHADO][0])
        print(f"   Relatório Detalhado: {len(relatorio)} linhas")

    rps = parse_rps(docs[DocType.RPS], adapter) if docs[DocType.RPS] else RPS()
    if docs[DocType.RPS]:
        print(f"   RPS: armazenagem R$ {rps.armazenagem}, etc.")
    else:
        print("   RPS: não encontrado — armazenagem ficará 0")

    tela_debito = parse_tela_debito(docs[DocType.TELA_DEBITO][0], adapter) \
        if docs[DocType.TELA_DEBITO] else None

    boletos = parse_boletos_inmetro(docs[DocType.BOLETO_INMETRO], adapter) \
        if docs[DocType.BOLETO_INMETRO] else []
    if boletos:
        print(f"   Boletos INMETRO: {len(boletos)} (total R$ {sum(b.valor_brl for b in boletos):.2f})")

    # ---- 5) Carregar pesos por item (se fornecido) ----
    pesos = None
    if args.pesos:
        with open(args.pesos) as f:
            pesos = json.load(f)

    # ---- 6) Aplicar regras de negócio ----
    print("\n⚙️  Aplicando regras...")
    inputs = aplicar_regras(
        di=di,
        rps=rps,
        relatorio=relatorio,
        boletos=boletos,
        consolidacao_alvo=consolidacao,
        pesos_por_item=pesos,
    )

    # ---- 7) Validar ----
    print("\n✅ Validando...")
    report = validar(di=di, rps=rps, inputs=inputs,
                     tela_debito=tela_debito, relatorio=relatorio)
    print(str(report))
    if not report.ok:
        print(f"\n⚠️  {len(report.falhas)} validação(ões) falharam.")
        print("    Capa será gerada mesmo assim, mas deve ser revisada manualmente.")

    # ---- 8) Escrever ----
    print(f"\n💾 Escrevendo {args.saida}...")
    escrever_capa(
        template_path=args.template,
        saida_path=args.saida,
        inputs=inputs,
        data_entrada_loja=args.data_entrada_loja,
    )
    print("✓ Pronto.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
