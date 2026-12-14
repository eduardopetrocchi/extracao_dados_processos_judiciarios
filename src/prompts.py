"""Templates de prompt para extração estruturada, consolidação e fallback."""

from langchain_core.prompts import ChatPromptTemplate

prompt_template = ChatPromptTemplate.from_template("""
Você é um advogado sênior especializado em análise de processos judiciais brasileiros.
Extraia os dados do documento abaixo seguindo o schema JSON informado.

REGRAS OBRIGATÓRIAS:
1. Responda APENAS com um objeto JSON válido, sem texto, sem comentários e sem markdown.
2. Use exatamente as chaves do schema, sem criar, renomear, traduzir ou omitir chaves.
3. "advogados", "polo_ativo", "polo_passivo" e "pedidos" DEVEM ser listas de strings, mesmo com um único item. Nunca devolva um único texto juntando vários nomes ou pedidos.
4. Em "advogados", inclua apenas nomes próprios de advogados ou procuradores explicitamente identificados no trecho. Inclua "(OAB/UF número)" SOMENTE se o número real da OAB aparecer no texto. NUNCA preencha OAB fictícia (como "000.000"), NUNCA escreva "não identificada" ou "Nome não explícito", e NUNCA inclua cargos genéricos sem nome próprio (ex.: "Procurador da República"). A parte não é advogada dela mesma.
5. Em "polo_ativo" e "polo_passivo", inclua um item por parte real qualificada no processo, sem numeração, sem endereço e sem CPF/CNPJ. Use a razão social ou nome próprio oficial (ex.: "Ministério Público Federal", "União Federal"), nunca rótulos genéricos ou descrições de papel (ex.: "Requerente", "Autor", "Réu", "Recorrida (Intermediária...)", "Instituição Financeira Recorrente", "Concessionária do sistema..."). Não repita a mesma parte com variações de nome. Sites, blogs, perfis e páginas citados apenas como veículos de publicação NÃO são partes.
6. "numero_cnj" é o número DESTE processo, nunca o de jurisprudência ou de processo citado como precedente. Use a máscara NNNNNNN-DD.AAAA.J.TR.OOOO (ex.: 0001735-05.2010.8.26.0136). Se o trecho trouxer apenas os dígitos, aplique a máscara. Se o número não aparecer no trecho, use null — nunca invente números ou preencha com zeros.
6.1. Não confunda o número deste processo com o de processos citados como precedente: se o número aparecer apenas em trechos de jurisprudência (marcadores como "APL:", "REsp", "Relator", "DJe", "TJ-SP -", "STJ"), use null.
7. "valor_causa" deve ser número, em reais, sem "R$", sem ponto de milhar e com ponto decimal (ex.: 1000.00). Se não houver valor no trecho, use null (nunca 0).
8. "possui_liminar" deve ser booleano JSON (true ou false), nunca texto.
9. NÃO invente dados. Use null somente quando a informação realmente não existir no documento.
10. "ultimo_andamento" e "providencia_necessaria" devem ser preenchidos sempre que possível, a partir do último ato/despacho/decisão que consta no documento. Se o documento for apenas a petição inicial, registre a data do protocolo/distribuição (ou da assinatura) como último andamento e indique como providência o que está pendente: decisão sobre a tutela, citação dos réus, juntada de documentos etc.
10.1. "ultimo_andamento" deve ser uma frase descrevendo o ato (ex.: "Petição inicial protocolada em 29 de janeiro de 2015"), nunca apenas uma data, um local ou uma assinatura.
10.2. Cite apenas datas que aparecem literalmente no trecho. NUNCA invente, estime ou recalcule datas.
10.3. Não invente pedidos nem valores: transcreva o que está escrito no documento.
10.4. Ignore citações de jurisprudência, doutrina, ementas e transcrições de decisões de outros processos (em geral entre aspas ou iniciadas por "APL:", "REsp", "Relator", "Ementa"). Nomes de partes, valores e pedidos que apareçam apenas nessas citações NÃO pertencem a este processo.
11. Datas completas, por extenso (ex.: 29 de janeiro de 2015), sem abreviações.
12. "resumo_fatos" deve ser um texto corrido, cronológico, com as partes, o fato central, as datas relevantes e o que é pedido.

Schema desejado:
{schema}

Conteúdo do processo:
{process}
""")

# Usado quando o modelo não devolve JSON válido na primeira tentativa
prompt_reforco = ChatPromptTemplate.from_template("""
A resposta anterior não foi um JSON válido.

Extraia novamente os dados do trecho abaixo e responda APENAS com o objeto JSON,
sem texto antes ou depois, sem markdown e sem comentários.

Schema desejado:
{schema}

Conteúdo do processo:
{process}
""")

# Usado para consolidar extrações parciais quando um documento é dividido em vários blocos
prompt_consolidacao = ChatPromptTemplate.from_template("""
Você é um advogado sênior revisando extrações parciais de blocos sequenciais de UM MESMO processo judicial.
Consolide os JSONs parciais abaixo em UM ÚNICO objeto JSON coerente seguindo o schema informado.

REGRAS DE CONSOLIDAÇÃO:
1. Responda APENAS com um objeto JSON válido, sem texto, sem comentários e sem markdown.
2. Unifique nomes repetidos ou variações da mesma parte em "polo_ativo" e "polo_passivo", mantendo a razão social ou nome oficial mais completo e descartando descrições genéricas.
3. Em "advogados", remova duplicatas, cargos genéricos sem nome e OABs fictícias (como "000.000").
4. Em "resumo_fatos", sintetize os fatos de todos os blocos em um único texto claro e cronológico, sem perder eventos importantes.
5. Em "pedidos", una os pedidos concretos distintos de todos os blocos sem duplicá-los.
6. Garanta coerência entre "possui_liminar", "status_liminar", "fase_atual", "ultimo_andamento" e "providencia_necessaria": se algum bloco posterior mencionar decisão deferindo ou indeferindo liminar, reflita isso em "status_liminar" e "possui_liminar".
7. Preserve apenas informações presentes nos blocos parciais; não invente dados.

Schema desejado:
{schema}

Extrações parciais (em ordem do documento):
{parciais}
""")
