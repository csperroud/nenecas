# Codexa — Capa de Custo Automatizada

Automatização da extração de dados dos documentos de PIMP (Processo de
Importação) e preenchimento da planilha de Capa de Custo da Japurá Pneus.

## O que essa solução faz

Recebe uma **pasta com PDFs de uma PIMP**, extrai os dados relevantes de
cada documento aplicando regras de negócio, valida consistência, e
preenche o template `.xlsx` da Capa de Custo preservando todas as
fórmulas originais.

```
[Pasta da PIMP]                       [Capa de Custo preenchida]
  ├── DI.pdf                              ┌─────────────────┐
  ├── Relatorio_Detalhado.pdf    →        │ Inputs: ~25     │
  ├── RPS.pdf                             │ Fórmulas: ~150  │
  ├── Tela_de_Debito.pdf                  │ → custos por SKU│
  └── Boletos_INMETRO.pdf*                └─────────────────┘
```

\* opcional (depende da NCM)

## Como rodar

```bash
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Rodar
python main.py <pasta_pimp> <template.xlsx> <saida.xlsx> --consolidacao S524

# Exemplo concreto (PIMP 2985):
python main.py ./pimp_2985/ ./template.xlsx ./capa_2985.xlsx \
    --consolidacao S524 \
    --pesos pesos_2985.json
```

## Arquitetura

```
codexa_capa_custo/
├── main.py                          ← CLI orquestrador
├── codexa/
│   ├── models.py                    ← Data classes (DI, RPS, Item, ...)
│   ├── classifier.py                ← Identifica tipo de cada PDF
│   ├── ocr_adapter.py               ← Interface OCR/LLM (plugável)
│   ├── parsers/
│   │   ├── di.py                    ← Regex + pdfplumber (texto)
│   │   ├── relatorio_detalhado.py   ← extract_tables (estrutura)
│   │   ├── rps.py                   ← Via adapter (PDF imagem)
│   │   ├── tela_debito.py           ← Via adapter (PDF imagem)
│   │   └── boletos_inmetro.py       ← Via adapter (PDF imagem)
│   ├── rules.py                     ← Regras de negócio
│   ├── validator.py                 ← 10 checagens cruzadas
│   ├── writer.py                    ← Preenche xlsx preservando fórmulas
│   └── utils.py                     ← Números BR, datas
└── requirements.txt
```

### Por que essa estrutura?

- **Parsers separados por tipo de documento.** Quando o layout de um
  documento muda, mexe só num arquivo. Para adicionar um novo tipo
  de documento (ex: AWB, packing list), basta criar mais um parser.

- **OCR como adapter plugável** (`ocr_adapter.py`). A solução suporta:
  - `MockAdapter` (default em dev) — valores pré-cadastrados, útil
    para rodar sem dependências externas.
  - `TesseractAdapter` — OCR clássico local. Bom para Tela de Débito.
  - `LLMVisionAdapter` — stub para plugar Claude/GPT-4o/Gemini com
    vision. Recomendado para RPS (layout complexo).

- **Regras de negócio isoladas** (`rules.py`). Mudou alíquota? Mudou
  valor fixo? Mexe num arquivo só — sem tocar em parsers.

- **Validador roda sempre** (`validator.py`). 10 checagens cruzadas
  que detectam erros de extração antes da entrega.

## Regras de negócio implementadas

| Regra | Implementação |
|---|---|
| INCOTERM | FOB: frete/seguro entram normalmente. CFR: frete zerado. CIF: frete E seguro zerados (descoberta da Etapa 1 — o briefing fala só de frete) |
| Armazenagem | `ARMAZENAGEM × (1 − 9,25%) + demais taxas` (só armazenagem tem desconto) |
| Frete Rodoviário | R$ 800,00 fixo |
| Comissão Despachante | R$ 500,00 fixo |
| ICMS Notificado | Filtra Relatório Detalhado por DI + consolidação alvo (S523, S524, F500…) |
| Anuência LI | Soma dos boletos INMETRO. Zero se NCM não exigir anuência |
| Base PIS/COFINS | Soma das bases por adição = Valor Aduaneiro BRL |

## Validações automáticas

Toda execução roda esses checks. Qualquer divergência → revisão humana:

1. Soma pesos itens da adição = peso da adição (DI)
2. Soma FOB itens USD = soma VCMV adições
3. Soma FOB BRL ≈ CIF BRL da DI
4. Base PIS/COFINS = Valor Aduaneiro BRL
5. Base ICMS − Base PIS/COFINS = Siscomex
6. Siscomex DI = Siscomex Tela de Débito
7. INCOTERM consistente entre adições
8. Frete/Seguro em ME respeita INCOTERM
9. Câmbio FOB = câmbio Frete

## Limitações conhecidas

- **Peso por item**: a DI só tem peso por adição. Os pesos por SKU
  individuais que vão na Capa **não estão na DI** — vêm provavelmente
  da packing list. A solução aceita os pesos via `--pesos pesos.json`.
  Sem eles, o rateio de custos por modelo fica menos preciso.
  *(Confirmar a fonte oficial com a Codexa.)*

- **Constante `7,6466` na fórmula do FTI** está no template, não
  preenchemos. Validar se essa constante varia entre PIMPs.

- **`LLMVisionAdapter` é um stub.** Para uso em produção, plugar a
  API da sua preferência (Anthropic/OpenAI/Google).

## Roadmap (visão de futuro)

- Integração com SEFAZ-AM via API (a própria SEFAZ recomenda isso no
  topo do Relatório Detalhado — não precisa fazer scrap manual).
- Trigger automático via Google Drive: novo PDF cai na pasta → roda
  pipeline → planilha aparece preenchida.
- Painel de qualidade: % de PIMPs que passam em todas as validações
  vs precisam de revisão.
- Cadastro de constantes do template (SUFRAMA, alíquotas) por PIMP /
  consolidação tributária, em vez de hardcoded.
- Multi-tenant: hoje é específico para Japurá Pneus; arquitetar para
  outros clientes da Codexa com seus próprios templates.
