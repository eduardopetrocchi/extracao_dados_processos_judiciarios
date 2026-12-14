"""Aplicação FastAPI para deploy na Vercel — extração estruturada de processos judiciais em PDF."""

import logging
import os
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles

from src.extractor import EmptyPDFTextError
from src.llm import AVAILABLE_MODELS
from src.service import MAX_UPLOAD_BYTES, ValidationError, extrair_pdf_bytes

logger = logging.getLogger(__name__)

PROVIDER_LABELS: dict[str, str] = {
    "gemini": "Gemini (Google)",
    "mistral": "Mistral AI",
    "groq": "Groq",
}

API_KEY_PLACEHOLDERS: dict[str, str] = {
    "gemini": "Cole sua API Key do Gemini",
    "mistral": "Cole sua API Key da Mistral",
    "groq": "Cole sua API Key da Groq",
}

app = FastAPI(
    title="Análise Processual — Extração de Processos Judiciais",
    description="API para extração estruturada de dados de peças e processos judiciais em PDF.",
    version="1.0.0",
)


@app.get("/api/health")
async def health() -> dict[str, str]:
    """Verificação de disponibilidade da função serverless."""
    return {"status": "ok"}


@app.get("/api/config")
async def get_config() -> dict:
    """Retorna provedores, modelos disponíveis, provedor padrão e limite de upload."""
    provider_keys = list(AVAILABLE_MODELS.keys())
    env_default = os.getenv("LLM_PROVIDER", "gemini").lower().strip()
    default_provider = env_default if env_default in provider_keys else provider_keys[0]

    providers = [
        {
            "id": key,
            "label": PROVIDER_LABELS.get(key, key),
            "placeholder": API_KEY_PLACEHOLDERS.get(key, "Cole sua API Key"),
            "models": AVAILABLE_MODELS[key],
        }
        for key in provider_keys
    ]

    return {
        "default_provider": default_provider,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
        "providers": providers,
    }


@app.post("/api/extract")
async def extract_process(
    file: UploadFile = File(...),
    provider: str = Form(...),
    model: str = Form(default=""),
    api_key: str = Form(...),
) -> dict:
    """Recebe um PDF e configurações do modelo e retorna Markdown + JSON estruturado."""
    filename = file.filename or ""
    pdf_bytes = await file.read()

    try:
        resultado = await run_in_threadpool(
            extrair_pdf_bytes,
            pdf_bytes=pdf_bytes,
            filename=filename,
            provider=provider,
            model=model or None,
            api_key=api_key,
        )
        return resultado
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmptyPDFTextError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except EnvironmentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Erro inesperado ao processar o PDF '%s'", filename)
        raise HTTPException(
            status_code=500,
            detail=f"Erro ao processar o PDF: {exc}",
        ) from exc


# Serve o frontend estático localmente (uvicorn); na Vercel, public/ é servido pela CDN.
_PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"
if _PUBLIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_PUBLIC_DIR), html=True), name="static")
