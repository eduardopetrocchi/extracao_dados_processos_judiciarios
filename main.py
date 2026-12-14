"""Ponto de entrada CLI para extração em lote de dados de processos em PDF."""

import argparse
import os

from src.extractor import extract_doc
from src.llm import create_llm
from src.parser import parse_res_llm
from src.prompts import prompt_template
from src.schema import FIELDS, SCHEMA
from src.storage import (
    display_json_table,
    save_json_process,
    save_markdown_process,
    show_process_result,
)


def processar_arquivo(
    file_path: str,
    llm,
    output_dir: str = "resultados",
    overwrite: bool = False,
) -> dict:
    """Executa o pipeline completo para um único arquivo PDF via CLI."""
    raw_response, source_text = extract_doc(
        SCHEMA,
        prompt_template,
        llm=llm,
        file_path=file_path,
    )
    dados = parse_res_llm(raw_response, FIELDS, source_text=source_text)
    if dados:
        dados["arquivo_origem"] = os.path.basename(file_path)
        save_json_process(dados, output_dir=output_dir, overwrite=overwrite)
        md_content = show_process_result(dados)
        save_markdown_process(
            md_content,
            dados,
            output_dir=output_dir,
            fallback=file_path,
        )
    return dados


def cli() -> None:
    parser = argparse.ArgumentParser(
        description="Extrai dados estruturados de petições/processos judiciais em PDF."
    )
    parser.add_argument(
        "caminho",
        nargs="?",
        help="Caminho para um arquivo PDF ou diretório contendo PDFs.",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        default="resultados",
        help="Diretório de saída para os JSONs/MDs (padrão: resultados).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Sobrescreve arquivos JSON já existentes.",
    )
    parser.add_argument(
        "--provider",
        choices=["gemini", "mistral", "groq"],
        default="gemini",
        help="Provedor de LLM a utilizar (padrão: gemini).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Modelo específico do provedor escolhido (opcional).",
    )
    parser.add_argument(
        "--tabela",
        action="store_true",
        help="Exibe a tabela consolidada dos JSONs salvos no diretório de saída.",
    )
    args = parser.parse_args()

    if args.caminho:
        llm = create_llm(provider=args.provider, model=args.model)
        if os.path.isdir(args.caminho):
            pdfs = sorted(
                os.path.join(args.caminho, f)
                for f in os.listdir(args.caminho)
                if f.lower().endswith(".pdf")
            )
            if not pdfs:
                print(f"Nenhum arquivo PDF encontrado em: {args.caminho}")
            for pdf in pdfs:
                print(f"\nProcessando: {pdf}")
                processar_arquivo(pdf, llm, output_dir=args.output_dir, overwrite=args.overwrite)
        else:
            processar_arquivo(args.caminho, llm, output_dir=args.output_dir, overwrite=args.overwrite)

    if args.tabela or not args.caminho:
        if os.path.exists(args.output_dir):
            df = display_json_table(args.output_dir)
            print(df.to_string(index=False))
        else:
            parser.print_help()


if __name__ == "__main__":
    cli()
