"""Leitura de PDFs (Docling ou pypdf) e orquestração das chamadas à LLM."""

import json
import os
import time

from src.prompts import prompt_consolidacao, prompt_reforco
from src.schema import ProcessoJudicial

# Fallback legado para chamadas antigas de parse_res_llm sem source_text explícito
ULTIMO_TEXTO: str | None = None

MIN_TEXT_CHARS = 50


class EmptyPDFTextError(ValueError):
    """Indica que o PDF não contém camada de texto pesquisável (ex.: documento escaneado)."""


def _tem_json(texto) -> bool:
    """Indica se a resposta do modelo contém um objeto JSON/dict válido."""
    if isinstance(texto, dict):
        return True
    if hasattr(texto, "model_dump"):
        return True
    try:
        texto_str = str(texto)
        inicio, fim = texto_str.find("{"), texto_str.rfind("}") + 1
        if inicio < 0 or fim <= 0:
            return False
        json.loads(texto_str[inicio:fim])
        return True
    except Exception:
        return False


def parse_doc(file_path: str) -> str:
    """Extrai o texto do PDF usando Docling (se disponível) ou pypdf."""
    try:
        from docling.document_converter import DocumentConverter

        converter = DocumentConverter()
        result = converter.convert(file_path)
        return result.document.export_to_markdown()
    except ImportError:
        from pypdf import PdfReader

        reader = PdfReader(file_path)
        paginas = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(p.strip() for p in paginas if p.strip())


def _dividir_em_blocos(texto: str, tamanho: int, sobreposicao: int = 1200) -> list[str]:
    """Divide o texto em blocos com sobreposição, cortando em quebras de linha."""
    if len(texto) <= tamanho:
        return [texto]

    blocos = []
    inicio = 0
    while inicio < len(texto):
        fim = min(inicio + tamanho, len(texto))
        if fim < len(texto):
            corte = texto.rfind("\n", inicio + int(tamanho * 0.6), fim)
            if corte != -1:
                fim = corte
        blocos.append(texto[inicio:fim])
        if fim >= len(texto):
            break
        inicio = max(fim - sobreposicao, inicio + 1)
    return blocos


def _eh_erro_recuperavel(exc: Exception) -> bool:
    mensagem = str(exc).lower()
    return any(
        termo in mensagem
        for termo in (
            "rate_limit",
            "rate limit",
            "429",
            "413",
            "too large",
            "tokens per minute",
            "json_validate",
            "failed to validate json",
            "temporarily unavailable",
            "503",
            "timeout",
        )
    )


def _extrair_conteudo_resposta(resposta):
    """Normaliza o retorno da chain (Pydantic, AIMessage ou dict) para dict ou str."""
    if hasattr(resposta, "model_dump"):
        return resposta.model_dump()
    if hasattr(resposta, "content"):
        return resposta.content
    return resposta


def _criar_chain(prompt, llm, use_structured_output: bool):
    if use_structured_output and hasattr(llm, "with_structured_output"):
        try:
            return prompt | llm.with_structured_output(ProcessoJudicial)
        except Exception:
            pass
    return prompt | llm


def _consolidar_respostas(
    respostas: list,
    schema: str,
    llm,
    use_structured_output: bool = True,
):
    """Consolida extrações parciais de múltiplos blocos em um único JSON coerente."""
    parciais_serializados = []
    for idx, resp in enumerate(respostas, start=1):
        if isinstance(resp, dict):
            texto = json.dumps(resp, ensure_ascii=False)
        else:
            texto = str(resp)
        parciais_serializados.append(f"--- Bloco {idx} ---\n{texto}")

    chain_consolidacao = _criar_chain(prompt_consolidacao, llm, use_structured_output)
    resultado = _extrair_conteudo_resposta(
        chain_consolidacao.invoke(
            {"schema": schema, "parciais": "\n\n".join(parciais_serializados)}
        )
    )
    if _tem_json(resultado):
        return resultado
    return respostas


def extract_doc(
    schema: str,
    prompt_template,
    llm,
    file_path: str,
    max_chars: int | None = None,
    sobreposicao: int = 1200,
    pausa: float = 2.0,
    tentativas: int = 4,
    prompt_retry=None,
    use_structured_output: bool = True,
    consolidar_blocos: bool = True,
) -> tuple[dict | str | list, str]:
    """Orquestra a leitura do PDF e a extração pela LLM, retornando (resposta, texto_fonte).

    Usa structured output (Pydantic) quando suportado pela LLM, sem pausas fixas
    entre blocos — aplicando backoff exponencial apenas em caso de rate limit.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Arquivo não encontrado: {file_path}")

    content = parse_doc(file_path)
    if len(content.strip()) < MIN_TEXT_CHARS:
        raise EmptyPDFTextError(
            "O PDF enviado não contém texto pesquisável suficiente para análise "
            "(pode ser um documento escaneado/imagem sem OCR)."
        )

    global ULTIMO_TEXTO
    ULTIMO_TEXTO = content

    resolved_max_chars = max_chars or getattr(llm, "recommended_max_chars", 24000)
    blocos = _dividir_em_blocos(content, resolved_max_chars, sobreposicao)
    print(f"Documento: {len(content):,} caracteres -> {len(blocos)} bloco(s) para análise")

    chain = _criar_chain(prompt_template, llm, use_structured_output)
    chain_texto = prompt_template | llm
    retry_prompt = prompt_retry if prompt_retry is not None else prompt_reforco
    chain_retry = retry_prompt | llm if retry_prompt is not None else None

    respostas = []
    for numero, bloco in enumerate(blocos, start=1):
        for tentativa in range(1, tentativas + 1):
            try:
                try:
                    bruto = chain.invoke({"schema": schema, "process": bloco})
                except Exception as structured_exc:
                    # Se o structured output falhar por validação de ferramenta/JSON, tenta texto puro
                    if use_structured_output and not _eh_erro_recuperavel(structured_exc):
                        bruto = chain_texto.invoke({"schema": schema, "process": bloco})
                    else:
                        raise

                resposta = _extrair_conteudo_resposta(bruto)

                if not _tem_json(resposta) and chain_retry is not None:
                    print(f"Bloco {numero}: resposta sem JSON válido, repetindo com reforço.")
                    resposta = _extrair_conteudo_resposta(
                        chain_retry.invoke({"schema": schema, "process": bloco})
                    )
                if not _tem_json(resposta):
                    raise ValueError("O modelo não devolveu um JSON válido para este bloco.")

                respostas.append(resposta)
                break
            except Exception as exc:
                if _eh_erro_recuperavel(exc) and tentativa < tentativas:
                    espera = min(pausa * (2 ** (tentativa - 1)), 15.0)
                    print(
                        f"Bloco {numero}: limite ou erro temporário atingido, "
                        f"aguardando {espera:.1f}s (tentativa {tentativa}/{tentativas})"
                    )
                    time.sleep(espera)
                else:
                    raise

    if len(respostas) == 1:
        return respostas[0], content

    if consolidar_blocos:
        try:
            consolidado = _consolidar_respostas(
                respostas,
                schema=schema,
                llm=llm,
                use_structured_output=use_structured_output,
            )
            return consolidado, content
        except Exception as exc:
            print(f"Consolidação via LLM falhou ({exc}); usando mesclagem determinística.")

    return respostas, content


def process_doc(
    schema: str,
    prompt_template,
    llm,
    file_path: str,
    max_chars: int | None = None,
    sobreposicao: int = 1200,
    pausa: float = 2.0,
    tentativas: int = 4,
    prompt_retry=None,
    use_structured_output: bool = True,
    consolidar_blocos: bool = True,
):
    """Mantém compatibilidade com chamadores antigos retornando apenas a resposta da LLM."""
    resposta, _ = extract_doc(
        schema=schema,
        prompt_template=prompt_template,
        llm=llm,
        file_path=file_path,
        max_chars=max_chars,
        sobreposicao=sobreposicao,
        pausa=pausa,
        tentativas=tentativas,
        prompt_retry=prompt_retry,
        use_structured_output=use_structured_output,
        consolidar_blocos=consolidar_blocos,
    )
    return resposta
