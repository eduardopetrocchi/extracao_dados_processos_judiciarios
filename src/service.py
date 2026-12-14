"""Camada de serviço para validação e extração de PDFs em memória (usada pela API web)."""

import os
import tempfile

from src.extractor import EmptyPDFTextError, extract_doc
from src.llm import AVAILABLE_MODELS, create_llm
from src.parser import parse_res_llm
from src.prompts import prompt_template
from src.schema import FIELDS, SCHEMA
from src.storage import build_markdown_filename, show_process_result

MAX_UPLOAD_BYTES = 4 * 1024 * 1024  # 4 MB (compatível com o limite de payload de 4,5 MB da Vercel)


class ValidationError(ValueError):
    """Erro de validação de entrada (arquivo, provedor, modelo ou API Key)."""


def extrair_pdf_bytes(
    pdf_bytes: bytes,
    filename: str,
    provider: str,
    model: str | None = None,
    api_key: str | None = None,
    max_upload_bytes: int = MAX_UPLOAD_BYTES,
) -> dict:
    """Valida os dados de entrada, executa a extração e retorna Markdown + JSON estruturado.

    Sempre exige a API Key informada pelo usuário e nunca usa fallback do ambiente do servidor.
    """
    if not filename or not filename.lower().endswith(".pdf"):
        raise ValidationError("Envie um arquivo no formato PDF (.pdf).")

    if not pdf_bytes:
        raise ValidationError("O arquivo PDF enviado está vazio.")

    if len(pdf_bytes) > max_upload_bytes:
        limite_mb = max_upload_bytes / (1024 * 1024)
        raise ValidationError(
            f"O arquivo excede o limite de {limite_mb:.0f} MB suportado pela aplicação."
        )

    if not pdf_bytes.lstrip().startswith(b"%PDF-"):
        raise ValidationError("O arquivo enviado não é um PDF válido.")

    user_api_key = (api_key or "").strip()
    if not user_api_key:
        raise ValidationError("Informe sua API Key para realizar a análise.")

    selected_provider = (provider or "").lower().strip()
    if selected_provider not in AVAILABLE_MODELS:
        raise ValidationError(
            f"Provedor '{selected_provider}' inválido. Use gemini, mistral ou groq."
        )

    allowed_models = {m["id"] for m in AVAILABLE_MODELS[selected_provider]}
    selected_model = (model or "").strip() or AVAILABLE_MODELS[selected_provider][0]["id"]
    if selected_model not in allowed_models:
        raise ValidationError(
            f"Modelo '{selected_model}' não disponível para o provedor '{selected_provider}'."
        )

    tmp_pdf_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_pdf:
            tmp_pdf.write(pdf_bytes)
            tmp_pdf_path = tmp_pdf.name

        llm = create_llm(
            provider=selected_provider,
            model=selected_model,
            api_key=user_api_key,
            allow_env_fallback=False,
        )
        raw_response, source_text = extract_doc(
            SCHEMA,
            prompt_template,
            llm=llm,
            file_path=tmp_pdf_path,
        )
        dados = parse_res_llm(raw_response, FIELDS, source_text=source_text)
        if not dados:
            raise EmptyPDFTextError(
                "Não foi possível extrair dados estruturados deste PDF."
            )

        dados["arquivo_origem"] = os.path.basename(filename)
        md_content = show_process_result(dados, display_output=False)
        filename_md = build_markdown_filename(dados, fallback=filename)

        return {
            "filename": filename_md,
            "markdown": md_content,
            "dados": dados,
            "provider": selected_provider,
            "model": selected_model,
        }
    finally:
        if tmp_pdf_path and os.path.exists(tmp_pdf_path):
            os.remove(tmp_pdf_path)
