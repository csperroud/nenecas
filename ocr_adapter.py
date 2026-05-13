"""
Adapter de OCR / Visão para os PDFs que vêm em imagem (RPS, Tela de Débito, Boletos).

Design: definimos uma interface única `OCRAdapter` com 2 métodos:

  - extract_text(pdf_path) -> str:
        OCR cru — retorna o texto da imagem (para Tesseract local ou Vision API).

  - extract_structured(pdf_path, schema) -> dict:
        Extração estruturada por LLM com visão (Claude/GPT-4V/Gemini).
        Recebe um schema JSON e retorna um dict.

Por que duas interfaces?
  - Tesseract é grátis e funciona offline para documentos limpos.
  - Mas o RPS tem layout complexo e linhas próximas — LLM com visão é
    muito mais robusto. Como o usuário escolheu abordagem híbrida,
    deixamos a estrutura pronta para os dois caminhos.

A implementação padrão `TesseractAdapter` faz OCR só (extract_text).
A `LLMVisionAdapter` é um STUB com pontos claros para você plugar:
seja Anthropic (Claude com vision), seja OpenAI (gpt-4o), seja Gemini.

Para fins de demonstração, a `MockAdapter` retorna valores pré-cadastrados
para a PIMP 2985 — assim a solução roda end-to-end sem credenciais externas.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol


class OCRAdapter(Protocol):
    def extract_text(self, pdf_path: Path | str) -> str: ...
    def extract_structured(self, pdf_path: Path | str, schema: dict) -> dict: ...


# --------------------------------------------------------------------------- #
# Tesseract (offline, grátis)                                                 #
# --------------------------------------------------------------------------- #

class TesseractAdapter:
    """
    OCR via Tesseract. Requer:
      - pip install pdf2image pytesseract pillow
      - apt-get install -y poppler-utils tesseract-ocr tesseract-ocr-por

    Bom para Tela de Débito (layout simples), inconsistente para RPS
    (texto pequeno, sobre fundo com marca d'água).
    """

    def __init__(self, lang: str = "por"):
        self.lang = lang

    def extract_text(self, pdf_path: Path | str) -> str:
        try:
            from pdf2image import convert_from_path
            import pytesseract
        except ImportError as e:
            raise RuntimeError(
                "TesseractAdapter requer 'pdf2image' e 'pytesseract'. "
                "Instale: pip install pdf2image pytesseract"
            ) from e

        pdf_path = Path(pdf_path)
        images = convert_from_path(str(pdf_path), dpi=300)
        return "\n".join(pytesseract.image_to_string(img, lang=self.lang) for img in images)

    def extract_structured(self, pdf_path: Path | str, schema: dict) -> dict:
        raise NotImplementedError(
            "TesseractAdapter não faz extração estruturada. "
            "Use LLMVisionAdapter ou parseie o texto manualmente."
        )


# --------------------------------------------------------------------------- #
# LLM com visão (stub para plugar Claude/GPT/Gemini)                          #
# --------------------------------------------------------------------------- #

class LLMVisionAdapter:
    """
    Stub para extração estruturada via LLM com visão.

    Para plugar:
      - Anthropic Claude: `pip install anthropic` e use `client.messages.create`
        com `image` content block + prompt instruindo retorno JSON.
      - OpenAI: `client.chat.completions.create` com `image_url` + JSON mode.
      - Google Gemini: `client.generate_content` com PIL Image + response_mime_type.

    O método `extract_structured` recebe um schema (dict com chaves esperadas
    e descrição de cada uma) e retorna o JSON parseado.
    """

    def __init__(self, provider: str = "anthropic", model: str | None = None):
        self.provider = provider
        self.model = model

    def extract_text(self, pdf_path: Path | str) -> str:
        # Implementação real: rasteriza páginas, manda para o modelo com
        # prompt "transcreva exatamente o texto que você vê".
        raise NotImplementedError(
            "Stub. Plugue aqui o cliente da sua API de visão preferida."
        )

    def extract_structured(self, pdf_path: Path | str, schema: dict) -> dict:
        # Implementação real:
        #   1. Rasterizar PDF -> lista de imagens base64
        #   2. Montar prompt do tipo:
        #        "Extraia os seguintes campos do documento anexado e retorne
        #         APENAS um JSON válido com o schema: {schema}.
        #         Use 0 para valores ausentes. Não inclua comentários."
        #   3. Chamar API com vision habilitado e response_format=json.
        #   4. Parsear JSON e retornar.
        raise NotImplementedError(
            "Stub. Plugue aqui o cliente da sua API de visão preferida."
        )


# --------------------------------------------------------------------------- #
# Mock — para rodar a solução end-to-end sem dependências externas            #
# --------------------------------------------------------------------------- #

class MockAdapter:
    """
    Mock que retorna respostas pré-cadastradas para arquivos conhecidos.
    Útil para desenvolvimento e testes — emula o que o LLM/OCR retornaria.

    Para outras PIMPs, alimente o `responses` com os valores esperados, ou
    troque para `TesseractAdapter` / `LLMVisionAdapter`.
    """

    def __init__(self, responses: dict[str, dict] | None = None):
        # responses: filename -> dict {schema_field: value}
        self.responses = responses or _MOCK_RESPONSES_DEFAULT

    def extract_text(self, pdf_path: Path | str) -> str:
        name = Path(pdf_path).name
        return self.responses.get(name, {}).get("_raw_text", "")

    def extract_structured(self, pdf_path: Path | str, schema: dict) -> dict:
        name = Path(pdf_path).name
        if name not in self.responses:
            raise RuntimeError(
                f"MockAdapter: nenhuma resposta cadastrada para {name}. "
                "Use TesseractAdapter ou LLMVisionAdapter, ou adicione ao mock."
            )
        out = {}
        for key in schema.get("fields", schema.keys()):
            if key in self.responses[name]:
                out[key] = self.responses[name][key]
        return out


# Valores conhecidos da PIMP 2985 (transcritos manualmente dos PDFs)
_MOCK_RESPONSES_DEFAULT = {
    "RPS_-_2985.pdf": {
        "armazenagem": 1568.80,
        "handling": 586.00,
        "infraestrutura": 570.66,
        "isps_code": 99.68,
        "pesagem": 130.02,
        "seguro_carga": 97.65,
        "servico_administrativo": 77.22,
        "vistoria": 469.53,
    },
    "TELA_DE_DEBITO_-_2985.pdf": {
        "receita": 7811,
        "valor": 192.79,
        "data": "2026-05-04",
    },
}
