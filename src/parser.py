"""Normalização, validação e mesclagem das respostas JSON da LLM."""

from difflib import SequenceMatcher
import json
import re
import unicodedata

from src import extractor

CAMPOS_LISTA = ("advogados", "polo_ativo", "polo_passivo", "pedidos")
VALORES_VAZIOS = {
    None,
    "",
    "null",
    "none",
    "não informado",
    "nao informado",
    "não informada",
    "nao informada",
    "não identificado",
    "nao identificado",
    "não identificada",
    "nao identificada",
    "n/a",
}
ROTULOS_GENERICOS = {
    "requerente",
    "requerentes",
    "autor",
    "autora",
    "autores",
    "exequente",
    "recorrente",
    "recorrentes",
    "apelante",
    "apelantes",
    "agravante",
    "agravantes",
    "impetrante",
    "impetrantes",
    "réu",
    "reu",
    "ré",
    "re",
    "réus",
    "reus",
    "requerido",
    "requerida",
    "requeridos",
    "executado",
    "executada",
    "executados",
    "recorrido",
    "recorrida",
    "recorridos",
    "apelado",
    "apelada",
    "agravado",
    "agravada",
    "parte",
    "empresa autora",
    "parte autora",
    "parte ré",
    "parte re",
    "parte requerida",
    "parte requerente",
}
PREFIXOS_DESCRITIVOS_POLO = (
    "instituicao financeira ",
    "recorrente ",
    "recorrida ",
    "recorrido ",
    "parte autora ",
    "parte re ",
    "parte requerida ",
    "parte requerente ",
    "concessionaria responsavel ",
    "concessionaria do sistema ",
)
CARGOS_SEM_NOME = {
    "advogado",
    "advogada",
    "procurador",
    "procuradora",
    "procurador da republica",
    "procuradora da republica",
    "procurador federal",
    "procurador do estado",
    "procurador municipal",
    "promotor de justica",
    "promotora de justica",
    "defensor publico",
    "defensora publica",
    "nome nao explicito",
    "nao explicito",
    "nao identificado",
    "nao identificada",
    "nao informado",
    "nao informada",
}
# Padrões com borda de palavra para evitar falsos positivos (ex.: "resp" em "responsabilidade")
PADROES_JURISPRUDENCIA = tuple(
    re.compile(padrao, re.IGNORECASE)
    for padrao in (
        r"\bapl\s*:",
        r"\bresp\b",
        r"\brelator(?:a)?\b",
        r"\bdje\b",
        r"\bementa\b",
        r"\bjulgado\s+em\b",
        r"\btj-[a-z]{2}\s*-",
        r"\bstj\b",
        r"\bstf\b",
        r"\bagrg\b",
        r"\bagint\b",
        r"\bedcl\b",
    )
)
PREFIXOS_VEICULO = ("blog ", "pagina ", "perfil ", "site ", "canal ")
STOPWORDS_NOME = {
    "de",
    "da",
    "do",
    "das",
    "dos",
    "e",
    "em",
    "s",
    "a",
    "sa",
    "ltda",
    "me",
    "epp",
    "eireli",
    "cia",
}
PRIORIDADE_STATUS_LIMINAR = {
    "não se aplica": 1,
    "nao se aplica": 1,
    "pendente": 2,
    "deferida": 3,
    "indeferida": 3,
}
PRIORIDADE_FASE = {
    "inicial": 1,
    "instrucao": 2,
    "sentenca": 3,
    "recurso": 4,
    "execucao": 5,
}
PADRAO_OAB_FAKE = re.compile(
    r"\s*\(\s*oab(?:/[a-z]{2})?\s*(?:0+(?:[.\-/]0+)*|n[aã]o\s+identificad[oa]|n[aã]o\s+informad[oa]|sem\s+n[uú]mero|n/a|xxx+)\s*\)",
    re.IGNORECASE,
)


def _chave_texto(texto: str) -> str:
    """Normaliza texto para comparação (sem acento, caixa, pontuação)."""
    sem_acento = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", sem_acento).split())


def _tokens_significativos(texto: str) -> set[str]:
    """Extrai tokens relevantes de um nome para detectar variações da mesma entidade."""
    return {t for t in _chave_texto(texto).split() if len(t) > 1 and t not in STOPWORDS_NOME}


def _deduplicar(itens: list[str], limiar: float = 0.88) -> list[str]:
    """Remove itens repetidos ou muito parecidos (ex.: 'Metropole'/'Metrópole')."""
    unicos = []
    for item in itens:
        chave = _chave_texto(item)
        repetido = False
        for mantido in unicos:
            outra = _chave_texto(mantido)
            if chave == outra or SequenceMatcher(None, chave, outra).ratio() >= limiar:
                repetido = True
                break
        if not repetido:
            unicos.append(item)
    return unicos


def _limpar_item(valor: str) -> str:
    item = re.sub(r"^\s*(?:[-*•]|\d{1,2}[.)])\s*", "", str(valor))
    return re.sub(r"\s+", " ", item).strip(" \t\"'")


def _para_lista(valor, campo: str = "") -> list[str] | None:
    """Garante que campos de lista sejam listas de strings limpas."""
    if valor is None:
        return None
    if isinstance(valor, list):
        itens = valor
    else:
        texto = str(valor).strip()
        if texto.lower() in VALORES_VAZIOS:
            return None
        if re.search(r"(?:;|\n|\s\|\s)", texto):
            itens = re.split(r"\s*(?:;|\n|\s\|\s)\s*", texto)
        elif campo == "advogados" and len(re.findall(r"\(OAB", texto)) > 1:
            itens = re.findall(r"[^,;]+?\(OAB[^)]*\)", texto)
        elif re.match(r"^\s*\d{1,2}[.)]\s", texto):
            itens = re.split(r"\s+\d{1,2}[.)]\s+", texto)
        elif campo in ("polo_ativo", "polo_passivo", "advogados") and ", " in texto:
            itens = re.split(r",\s+", texto)
        else:
            itens = [texto]

    limpos = []
    for item in itens:
        item = _limpar_item(item)
        if item.lower() in VALORES_VAZIOS:
            continue
        if campo in ("polo_ativo", "polo_passivo") and item.lower() in ROTULOS_GENERICOS:
            continue
        limpos.append(item)

    limpos = _deduplicar(limpos)
    return limpos or None


def _para_bool(valor):
    if valor is None or isinstance(valor, bool):
        return valor
    texto = str(valor).strip().lower()
    if texto in {"true", "sim", "s", "1", "positivo"}:
        return True
    if texto in {"false", "não", "nao", "n", "0", "negativo"}:
        return False
    return valor


def _para_numero(valor):
    if valor is None:
        return valor
    if isinstance(valor, bool):
        return None
    if isinstance(valor, float) and valor.is_integer():
        return int(valor)
    if isinstance(valor, (int, float)):
        return valor
    texto = re.sub(r"[^\d,.]", "", str(valor))
    if "," in texto and "." in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        numero = float(texto)
    except ValueError:
        return None
    return int(numero) if numero.is_integer() else numero


def _formatar_cnj(valor) -> str | None:
    """Aplica a máscara NNNNNNN-DD.AAAA.J.TR.OOOO a partir dos dígitos."""
    if not valor:
        return valor
    digitos = re.sub(r"\D", "", str(valor))
    if not digitos:
        return None
    if set(digitos) == {"0"}:
        return None  # número inventado (máscara zerada)
    if len(digitos) == 20:
        return (
            f"{digitos[:7]}-{digitos[7:9]}.{digitos[9:13]}."
            f"{digitos[13]}.{digitos[14:16]}.{digitos[16:]}"
        )
    return str(valor).strip()


def _normalizar_status_liminar(valor: str | None) -> str | None:
    if not isinstance(valor, str):
        return valor
    status = _chave_texto(valor)
    if status in {"deferida", "concedida", "deferido", "concedido"}:
        return "deferida"
    if status in {"indeferida", "negada", "indeferido", "negado"}:
        return "indeferida"
    if status in {"pendente", "aguardando", "em analise"}:
        return "pendente"
    if status in {"nao se aplica", "inaplicavel"}:
        return "não se aplica"
    return valor.strip()


def _normalizar_processo(dados: dict) -> dict:
    """Ajusta tipos e formatos do JSON retornado pela LLM."""
    for campo, valor in list(dados.items()):
        if isinstance(valor, str) and valor.strip().lower() in VALORES_VAZIOS:
            dados[campo] = None

    for campo in CAMPOS_LISTA:
        if campo in dados:
            dados[campo] = _para_lista(dados[campo], campo)

    if "possui_liminar" in dados:
        dados["possui_liminar"] = _para_bool(dados["possui_liminar"])
    if "valor_causa" in dados:
        dados["valor_causa"] = _para_numero(dados["valor_causa"])
        if dados["valor_causa"] is not None and dados["valor_causa"] <= 0:
            dados["valor_causa"] = None  # 0 ou negativo indica ausência, não valor real
    if dados.get("numero_cnj"):
        dados["numero_cnj"] = _formatar_cnj(dados["numero_cnj"])
    if isinstance(dados.get("status_liminar"), str):
        dados["status_liminar"] = _normalizar_status_liminar(dados["status_liminar"])

    for campo, valor in dados.items():
        if isinstance(valor, str):
            dados[campo] = valor.strip()

    return dados


def _limpar_advogados(dados: dict) -> dict:
    """Remove OABs fictícias, cargos genéricos e nomes que na verdade são partes."""
    advogados = dados.get("advogados") or []
    partes = {
        _chave_texto(parte)
        for parte in (dados.get("polo_ativo") or []) + (dados.get("polo_passivo") or [])
    }

    limpos = []
    for advogado in advogados:
        sem_oab_fake = PADRAO_OAB_FAKE.sub("", str(advogado)).strip(" -–,;:")
        nome_base = re.split(r"\(\s*oab", sem_oab_fake, flags=re.IGNORECASE)[0].strip()
        chave_nome = _chave_texto(nome_base)

        if not chave_nome or chave_nome in CARGOS_SEM_NOME:
            continue
        if any(termo in chave_nome for termo in ("nao explicito", "nao identificad", "nao informad")):
            continue
        if chave_nome in partes:
            continue

        limpos.append(sem_oab_fake)

    dados["advogados"] = _deduplicar(limpos) or None
    return dados


def _eh_jurisprudencia(numero_cnj: str | None, texto: str | None = None) -> bool:
    """Verifica se TODAS as ocorrências do número aparecem apenas em citações de jurisprudência."""
    texto_ref = extractor.ULTIMO_TEXTO if texto is None else texto
    if not numero_cnj or not texto_ref:
        return False

    digitos = re.sub(r"\D", "", numero_cnj)
    padroes_busca = [re.escape(numero_cnj)]
    if digitos and digitos != numero_cnj:
        padroes_busca.append(re.escape(digitos))

    matches = []
    for padrao in padroes_busca:
        matches.extend(re.finditer(padrao, texto_ref))

    if not matches:
        return False

    # Se ao menos uma ocorrência estiver fora de contexto de jurisprudência, é o CNJ do processo
    for match in matches:
        inicio = max(0, match.start() - 300)
        fim = min(len(texto_ref), match.end() + 300)
        janela = texto_ref[inicio:fim]
        if not any(padrao.search(janela) for padrao in PADROES_JURISPRUDENCIA):
            return False

    return True


def _filtrar_polos(dados: dict) -> dict:
    """Remove veículos de publicação, rótulos descritivos e variações redundantes no mesmo polo."""
    for campo in ("polo_ativo", "polo_passivo"):
        itens = dados.get(campo) or []

        # Filtra veículos e descrições genéricas de papel processual
        candidatos = []
        for item in itens:
            chave = _chave_texto(item)
            if not chave or chave in ROTULOS_GENERICOS:
                continue
            if chave.startswith(PREFIXOS_VEICULO) or chave.startswith(PREFIXOS_DESCRITIVOS_POLO):
                continue
            candidatos.append(item)

        chaves = [(_chave_texto(item), _tokens_significativos(item), item) for item in candidatos]
        todas_chaves = [c for c, _, _ in chaves]

        mantidos = []
        for idx, (chave, tokens, item) in enumerate(chaves):
            if chave == "inss" and any(
                "instituto nacional do seguro social" in c for c in todas_chaves
            ):
                continue
            # Remove nome completamente contido em outro mais específico do mesmo polo
            if any(
                j != idx and chave != outra and chave in outra
                for j, outra in enumerate(todas_chaves)
            ):
                continue
            # Remove variação curta cujos tokens relevantes são subconjunto de um nome mais completo
            if len(tokens) >= 2 and any(
                j != idx
                and len(outros_tokens) > len(tokens)
                and tokens.issubset(outros_tokens)
                for j, (_, outros_tokens, _) in enumerate(chaves)
            ):
                continue
            mantidos.append(item)

        dados[campo] = mantidos or None
    return dados


def _reconciliar_campos(dados: dict) -> dict:
    """Garante coerência interna entre campos correlacionados."""
    status = dados.get("status_liminar")
    if status in ("deferida", "indeferida", "pendente"):
        dados["possui_liminar"] = True
    elif dados.get("possui_liminar") is False and not status:
        dados["status_liminar"] = "não se aplica"

    if not dados.get("nome") and dados.get("polo_ativo"):
        dados["nome"] = dados["polo_ativo"][0]

    return dados


def _validar(dados: dict, source_text: str | None = None) -> dict:
    """Descarta dados de jurisprudência, limpa polos e reconcilia coerência."""
    if _eh_jurisprudencia(dados.get("numero_cnj"), texto=source_text):
        print(f"numero_cnj {dados['numero_cnj']} ignorado: pertence a jurisprudência citada.")
        dados["numero_cnj"] = None
    dados = _filtrar_polos(dados)
    dados = _limpar_advogados(dados)
    return _reconciliar_campos(dados)


def _escolher_status_liminar(atual: str | None, novo: str | None) -> str | None:
    if not atual:
        return novo
    if not novo:
        return atual
    prio_atual = PRIORIDADE_STATUS_LIMINAR.get(_chave_texto(atual), 0)
    prio_novo = PRIORIDADE_STATUS_LIMINAR.get(_chave_texto(novo), 0)
    return novo if prio_novo >= prio_atual else atual


def _escolher_fase(atual: str | None, novo: str | None) -> str | None:
    if not atual:
        return novo
    if not novo:
        return atual
    prio_atual = PRIORIDADE_FASE.get(_chave_texto(atual), 0)
    prio_novo = PRIORIDADE_FASE.get(_chave_texto(novo), 0)
    return novo if prio_novo >= prio_atual else atual


def _mesclar_parciais(
    parciais: list[dict],
    required_fields,
    source_text: str | None = None,
) -> dict:
    """Combina as extrações dos vários blocos de um mesmo documento."""
    if len(parciais) == 1:
        return _validar(parciais[0], source_text=source_text)

    final = {campo: None for campo in required_fields}
    resumos = []

    for parcial in parciais:
        for campo in required_fields:
            valor = parcial.get(campo)
            if valor in (None, "", [], {}):
                continue
            if campo in CAMPOS_LISTA:
                atuais = final[campo] or []
                for item in valor:
                    if item not in atuais:
                        atuais.append(item)
                final[campo] = atuais
            elif campo == "possui_liminar":
                final[campo] = bool(final[campo]) or bool(valor)
            elif campo == "status_liminar":
                final[campo] = _escolher_status_liminar(final[campo], valor)
            elif campo == "fase_atual":
                final[campo] = _escolher_fase(final[campo], valor)
            elif campo in ("ultimo_andamento", "providencia_necessaria"):
                # O final do documento traz o ato mais recente
                final[campo] = valor
            elif campo == "resumo_fatos" and isinstance(valor, str):
                resumos.append(valor)
            elif final[campo] is None:
                # Demais campos (qualificação, CNJ, órgão, valor): prevalece o primeiro bloco
                final[campo] = valor

    if resumos:
        resumos_unicos = _deduplicar(resumos, limiar=0.75)
        final["resumo_fatos"] = " ".join(resumos_unicos)

    for campo in CAMPOS_LISTA:
        if final.get(campo):
            final[campo] = _deduplicar(final[campo])

    return _validar(final, source_text=source_text)


def _extrair_dict_resposta(resposta) -> dict | None:
    """Converte resposta da LLM (dict, Pydantic ou string JSON) em dicionário."""
    if isinstance(resposta, dict):
        return dict(resposta)
    if hasattr(resposta, "model_dump"):
        return resposta.model_dump()

    texto = str(resposta)
    start_idx = texto.find("{")
    end_idx = texto.rfind("}") + 1
    if start_idx == -1 or end_idx == 0:
        print("Resposta sem JSON identificável.")
        return None
    return json.loads(texto[start_idx:end_idx])


def parse_res_llm(
    response_text: str | dict | list,
    required_fields,
    source_text: str | None = None,
) -> dict:
    """Extrai, normaliza e (se necessário) mescla o JSON retornado pela LLM."""
    respostas = response_text if isinstance(response_text, list) else [response_text]

    parciais = []
    for resposta in respostas:
        try:
            dados = _extrair_dict_resposta(resposta)
            if dados is None:
                continue
            for campo in required_fields:
                dados.setdefault(campo, None)
            parciais.append(_normalizar_processo(dados))
        except Exception as e:
            print(f"Erro ao parsear JSON: {e}")

    if not parciais:
        return {}

    return _mesclar_parciais(parciais, required_fields, source_text=source_text)
