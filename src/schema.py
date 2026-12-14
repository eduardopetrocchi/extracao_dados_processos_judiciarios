"""Definição do schema JSON, modelo Pydantic e campos esperados na extração."""

from pydantic import BaseModel, Field


class ProcessoJudicial(BaseModel):
    """Estrutura tipada dos dados extraídos de um processo judicial."""

    nome: str | None = Field(
        default=None,
        description="Nome completo ou razão social da parte principal (autor/requerente).",
    )
    documento: str | None = Field(
        default=None,
        description="CPF ou CNPJ da parte principal, formatado, se constar no texto.",
    )
    advogados: list[str] | None = Field(
        default=None,
        description=(
            "Lista de advogados explicitamente nomeados. Inclua '(OAB/UF número)' "
            "somente se o número real da OAB constar no documento; nunca invente zeros."
        ),
    )
    numero_cnj: str | None = Field(
        default=None,
        description="Número único deste processo no padrão NNNNNNN-DD.AAAA.J.TR.OOOO.",
    )
    orgao_julgador: str | None = Field(
        default=None,
        description="Tribunal, comarca/seção judiciária e vara ou turma julgadora.",
    )
    classe_processual: str | None = Field(
        default=None,
        description="Ex.: Ação Civil Pública, Ação Cominatória, Recurso Especial.",
    )
    valor_causa: float | None = Field(
        default=None,
        description="Valor da causa em reais (número positivo, sem símbolo e sem separador de milhar).",
    )
    polo_ativo: list[str] | None = Field(
        default=None,
        description="Um item por autor/requerente/exequente/recorrente (nome próprio real).",
    )
    polo_passivo: list[str] | None = Field(
        default=None,
        description="Um item por réu/requerido/executado/recorrido (nome próprio real).",
    )
    resumo_fatos: str | None = Field(
        default=None,
        description="Resumo claro e cronológico dos fatos alegados no documento.",
    )
    pedidos: list[str] | None = Field(
        default=None,
        description="Um item por pedido concreto feito ao juízo ou tribunal.",
    )
    possui_liminar: bool | None = Field(
        default=None,
        description="true se houver pedido de tutela de urgência/antecipada ou liminar.",
    )
    status_liminar: str | None = Field(
        default=None,
        description="Um de: deferida, indeferida, pendente ou não se aplica.",
    )
    fase_atual: str | None = Field(
        default=None,
        description="Um de: Inicial, Instrução, Sentença, Recurso ou Execução.",
    )
    ultimo_andamento: str | None = Field(
        default=None,
        description="Frase descrevendo o último ato, despacho ou decisão mencionado no documento.",
    )
    providencia_necessaria: str | None = Field(
        default=None,
        description="Próxima ação pendente do advogado/juízo e prazo, se houver.",
    )


SCHEMA = """
{
  "nome": "string: nome completo ou razão social da parte principal",
  "documento": "string: CPF ou CNPJ, formatado (null se ausente)",
  "advogados": ["string: Nome completo do advogado; inclua (OAB/UF número) somente se o número real constar no documento"],

  "numero_cnj": "string: número único no padrão NNNNNNN-DD.AAAA.J.TR.OOOO",
  "orgao_julgador": "string: tribunal, comarca e vara",
  "classe_processual": "string: ex. Ação Cominatória, Execução Fiscal, Procedimento Comum",
  "valor_causa": "number: valor da causa em reais, sem símbolo e sem separador de milhar",

  "polo_ativo": ["string: um item por autor/requerente/exequente"],
  "polo_passivo": ["string: um item por réu/requerido/executado"],
  "resumo_fatos": "string: resumo claro e cronológico dos fatos alegados na inicial",
  "pedidos": ["string: um item por pedido feito ao juiz"],
  "possui_liminar": "boolean: true se houver pedido de tutela de urgência/liminar",
  "status_liminar": "string: deferida, indeferida, pendente ou não se aplica",

  "fase_atual": "string: Inicial, Instrução, Sentença, Recurso ou Execução",
  "ultimo_andamento": "string: último ato, despacho ou decisão mencionado no documento",
  "providencia_necessaria": "string: próxima ação do advogado e prazo, se houver"
}
"""

FIELDS = (
    "nome",
    "documento",
    "advogados",
    "numero_cnj",
    "orgao_julgador",
    "classe_processual",
    "valor_causa",
    "polo_ativo",
    "polo_passivo",
    "resumo_fatos",
    "pedidos",
    "possui_liminar",
    "status_liminar",
    "fase_atual",
    "ultimo_andamento",
    "providencia_necessaria",
)
