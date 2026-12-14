"""Persistência em JSON/Markdown e exibição de resultados."""

import json
import os
import re

from src.schema import FIELDS


def _nome_arquivo(valor: str) -> str:
    """Sanitiza um texto para uso como nome de arquivo."""
    return re.sub(r'[\\/:*?"<>|]+', "-", str(valor).strip())


def build_markdown_filename(
    result: dict,
    cnj_field: str = "numero_cnj",
    fallback: str | None = None,
) -> str:
    """Gera um nome de arquivo .md sanitizado com base no CNJ ou no arquivo de origem."""
    cnj = result.get(cnj_field)
    if cnj:
        base = _nome_arquivo(cnj)
    else:
        origem = result.get("arquivo_origem") or fallback or "processo"
        base_origem = os.path.splitext(os.path.basename(str(origem)))[0]
        base = f"sem_cnj_{_nome_arquivo(base_origem)}"
    return f"{base}.md"


def _formatar_moeda(valor) -> str:
    """Formata um número em reais no padrão brasileiro (ex.: R$ 1.000.000,00)."""
    if valor is None:
        return "Não informado"
    if isinstance(valor, (int, float)):
        formatado = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {formatado}"
    return str(valor)


def _formatar_lista_inline(itens) -> str:
    if isinstance(itens, list) and itens:
        return "; ".join(str(item) for item in itens)
    if itens:
        return str(itens)
    return "Não informado"


def _formatar_lista_bullets(itens) -> str:
    if isinstance(itens, list) and itens:
        return "\n" + "\n".join(f"  - {item}" for item in itens)
    if itens:
        return f" {itens}"
    return " Não informado"


def _formatar_liminar(possui_liminar, status_liminar) -> str:
    if possui_liminar is True:
        status = status_liminar or "pendente"
        return f"Sim ({status})"
    if possui_liminar is False:
        return "Não"
    if status_liminar:
        return str(status_liminar)
    return "Não informado"


def save_json_process(
    new_data: dict,
    output_dir: str = "resultados",
    cnj_field: str = "numero_cnj",
    overwrite: bool = False,
    fallback: str | None = None,
    required_fields=FIELDS,
) -> str | None:
    """Salva os dados extraídos de UM processo em resultados/{numero_cnj}.json.

    Se o processo não tiver numero_cnj (comum em petições isoladas), usa o nome
    do arquivo de origem para não sobrescrever outro processo:
    resultados/sem_cnj_<arquivo>.json.
    """
    if not new_data:
        print("Nenhum dado para salvar.")
        return None

    preenchidos = [c for c in required_fields if new_data.get(c) not in (None, "", [], {})]
    if len(preenchidos) < 3:
        print(f"Extração vazia ({len(preenchidos)} campo(s)): arquivo NÃO salvo.")
        return None

    cnj = new_data.get(cnj_field)
    if cnj:
        nome_arquivo = _nome_arquivo(cnj)
    else:
        origem = new_data.get("arquivo_origem") or fallback
        if not origem:
            print("Processo sem numero_cnj e sem arquivo de origem: impossível nomear o arquivo.")
            return None
        base = os.path.splitext(os.path.basename(str(origem)))[0]
        nome_arquivo = "sem_cnj_" + _nome_arquivo(base)

    path_json = os.path.join(output_dir, f"{nome_arquivo}.json")

    if os.path.exists(path_json) and not overwrite:
        print(f"Processo nº {cnj or nome_arquivo} já registrado em: {path_json}")
        return path_json

    os.makedirs(output_dir, exist_ok=True)
    with open(path_json, "w", encoding="utf-8") as f:
        json.dump(new_data, f, indent=2, ensure_ascii=False)

    print(f"Processo nº {cnj or nome_arquivo} salvo em: {path_json}")
    return path_json


def show_process_result(
    result: dict,
    numero_cnj: str | None = None,
    fields=None,
    display_output: bool = True,
) -> str:
    """Gera (e opcionalmente exibe) um resumo completo em Markdown do processo analisado."""
    cnj = numero_cnj or result.get("numero_cnj") or "Não informado"
    nome = result.get("nome") or "Não informado"
    documento = result.get("documento")
    parte_principal = f"{nome} ({documento})" if documento else nome

    liminar_fmt = _formatar_liminar(result.get("possui_liminar"), result.get("status_liminar"))
    pedidos_fmt = _formatar_lista_bullets(result.get("pedidos"))
    polo_ativo_fmt = _formatar_lista_inline(result.get("polo_ativo"))
    polo_passivo_fmt = _formatar_lista_inline(result.get("polo_passivo"))
    advogados_fmt = _formatar_lista_inline(result.get("advogados"))
    resumo_fatos = result.get("resumo_fatos") or "Não informado"

    md = (
        f"### Resumo do processo: *nº {cnj}*\n\n"
        f"#### Identificação\n"
        f"- **Parte Principal:** {parte_principal}\n"
        f"- **Órgão Julgador:** {result.get('orgao_julgador') or 'Não informado'}\n"
        f"- **Classe Processual:** {result.get('classe_processual') or 'Não informado'}\n"
        f"- **Valor da Causa:** {_formatar_moeda(result.get('valor_causa'))}\n"
        f"- **Fase Atual:** {result.get('fase_atual') or 'Não informado'}\n"
        f"- **Tutela de Urgência / Liminar:** {liminar_fmt}\n\n"
        f"#### Partes e Representação\n"
        f"- **Polo Ativo:** {polo_ativo_fmt}\n"
        f"- **Polo Passivo:** {polo_passivo_fmt}\n"
        f"- **Advogados:** {advogados_fmt}\n\n"
        f"#### Resumo dos Fatos\n"
        f"{resumo_fatos}\n\n"
        f"#### Pedidos\n"
        f"- **Pedidos do Processo:**{pedidos_fmt}\n\n"
        f"#### Andamento e Providências\n"
        f"- **Último Andamento:** {result.get('ultimo_andamento') or 'Não informado'}\n"
        f"- **Providência Necessária:** {result.get('providencia_necessaria') or 'Não informado'}\n"
    )

    if display_output:
        try:
            from IPython import get_ipython

            if get_ipython() is not None:
                from IPython.display import Markdown, display

                display(Markdown(md))
                return md
        except ImportError:
            pass
        print(md)

    return md


def save_markdown_process(
    md_content: str,
    result: dict,
    output_dir: str = "resultados",
    cnj_field: str = "numero_cnj",
    fallback: str | None = None,
) -> tuple[str, str]:
    """Salva o resumo em Markdown em arquivo .md e retorna (caminho, nome_arquivo)."""
    filename = build_markdown_filename(result, cnj_field=cnj_field, fallback=fallback)
    os.makedirs(output_dir, exist_ok=True)
    path_md = os.path.join(output_dir, filename)
    with open(path_md, "w", encoding="utf-8") as f:
        f.write(md_content)
    return path_md, filename


def display_json_table(path_json: str):
    """Lê os JSONs de processos (arquivo ou pasta) e retorna um DataFrame do Pandas."""
    try:
        import pandas as pd
    except ImportError as exc:
        raise ImportError(
            "A opção --tabela requer o pacote 'pandas'. Instale-o com: pip install pandas"
        ) from exc

    if os.path.isdir(path_json):
        arquivos = sorted(
            os.path.join(path_json, nome)
            for nome in os.listdir(path_json)
            if nome.endswith(".json")
        )
    else:
        arquivos = [path_json]

    data = []
    for arquivo in arquivos:
        with open(arquivo, "r", encoding="utf-8") as f:
            conteudo = json.load(f)
        data.extend(conteudo if isinstance(conteudo, list) else [conteudo])

    # Remove duplicados pelo numero_cnj (mantém a versão mais recente)
    if data and all(item.get("numero_cnj") for item in data):
        unicos = {}
        for item in data:
            unicos[str(item["numero_cnj"]).strip()] = item
        data = list(unicos.values())

    return pd.json_normalize(data)
