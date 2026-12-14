"""Pacote de extração de dados de processos judiciais."""

from src.extractor import EmptyPDFTextError, extract_doc, parse_doc, process_doc
from src.llm import AVAILABLE_MODELS, create_gemini_llm, create_llm, create_mistral_llm
from src.parser import parse_res_llm
from src.prompts import prompt_consolidacao, prompt_reforco, prompt_template
from src.schema import FIELDS, SCHEMA, ProcessoJudicial
from src.service import ValidationError, extrair_pdf_bytes
from src.storage import (
    build_markdown_filename,
    display_json_table,
    save_json_process,
    save_markdown_process,
    show_process_result,
)

__all__ = [
    "AVAILABLE_MODELS",
    "EmptyPDFTextError",
    "FIELDS",
    "ProcessoJudicial",
    "SCHEMA",
    "ValidationError",
    "build_markdown_filename",
    "create_gemini_llm",
    "create_llm",
    "create_mistral_llm",
    "display_json_table",
    "extract_doc",
    "extrair_pdf_bytes",
    "parse_doc",
    "parse_res_llm",
    "process_doc",
    "prompt_consolidacao",
    "prompt_reforco",
    "prompt_template",
    "save_json_process",
    "save_markdown_process",
    "show_process_result",
]
