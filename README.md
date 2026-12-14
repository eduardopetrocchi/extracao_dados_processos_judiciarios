# Extração de Dados de Processos Judiciais

Aplicação web em **FastAPI + HTML/CSS/JS** (pronta para deploy na **Vercel** com Python Serverless Functions) e CLI em Python para converter petições e processos judiciais em PDF em dados estruturados (JSON) e resumos em Markdown. A aplicação utiliza `pypdf` (ou `docling`, quando instalado localmente) para extrair o conteúdo dos documentos e LLMs (**Gemini**, **Mistral** ou **Groq**) com *structured outputs* para identificar campos processuais, normalizar os dados e gerar relatórios.

## Funcionalidades

- Interface web estática (`public/`) servida pela CDN da Vercel integrada à API FastAPI (`api/index.py`), com seleção de provedor (Gemini, Mistral ou Groq), catálogo atualizado de modelos e campo obrigatório para a API Key do próprio usuário (nunca armazenada no servidor).
- Upload de PDFs de até 4 MB (compatível com o limite de payload de 4,5 MB das Vercel Functions) com detecção automática de documentos sem texto pesquisável (escaneados).
- Visualização em abas (**Visualização**, **Código .md** e **Dados JSON**), cópia rápida e download direto em `.md` e `.json`.
- Análise estruturada com Pydantic (*structured output*), chunking adaptativo sem pausas fixas e consolidação semântica em documentos longos.
- Normalização de nomes, listas, valores monetários, status de liminar e números CNJ, com validação contextual contra jurisprudência citada.
- CLI (`main.py`) para processamento em lote de diretórios e tabela consolidada opcional com Pandas.

## Dados extraídos

- Parte principal, CPF/CNPJ, advogados (com OAB real quando presente) e polos ativo/passivo.
- Número CNJ, órgão julgador, classe processual e valor da causa.
- Resumo cronológico dos fatos, pedidos, tutela de urgência/liminar e status da liminar.
- Fase atual, último andamento e providência necessária.

## Requisitos

- Python 3.12 ou superior (exigido pelo runtime Python da Vercel e por `google-genai>=3.9.0`).
- Uma chave de API própria do provedor escolhido (**Gemini**, **Mistral** ou **Groq**).

## Instalação local

```bash
git clone https://github.com/eduardopetrocchi/extracao_dados_processos_judiciarios.git
cd extracao_dados_processos_judiciarios

python -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements.txt
```

No Windows, ative o ambiente virtual com:

```powershell
.venv\Scripts\Activate.ps1
```

## Uso

### Aplicação Web (Local)

Execute com Uvicorn:

```bash
uvicorn api.index:app --reload
```

Acesse `http://localhost:8000`.

Ou, com a CLI da Vercel instalada:

```bash
vercel dev
```

> Na interface web, a API Key é sempre informada pelo usuário na sessão e utilizada apenas naquela requisição (nunca recorre a chaves do servidor).

### Deploy na Vercel

1. Faça push do repositório para a branch `main` no GitHub (ou execute `vercel --prod` pela CLI).
2. No painel da [Vercel](https://vercel.com/), importe o repositório.
3. A Vercel detecta automaticamente [`vercel.json`](vercel.json), serve os arquivos estáticos de `public/` pela CDN e publica a API FastAPI em `api/index.py` com `maxDuration` de 300s (Fluid Compute).
4. Não é obrigatório configurar variáveis de ambiente de API Key, pois cada usuário informa sua própria chave na interface. (Opcionalmente, defina `LLM_PROVIDER=gemini` para escolher o provedor pré-selecionado.)

### CLI (uso local em lote)

Para a CLI, copie o arquivo de exemplo e configure sua chave no `.env`:

```bash
cp .env.example .env
```

Processar um PDF:

```bash
python main.py caminho/para/processo.pdf
```

Escolher provedor e modelo:

```bash
python main.py caminho/para/processo.pdf --provider gemini --model gemini-4-hydrogen
```

Processar todos os PDFs de um diretório:

```bash
python main.py caminho/para/pasta --output-dir resultados --overwrite
```

Exibir a tabela consolidada dos resultados (requer `pip install pandas`):

```bash
python main.py --tabela
```

### Notebook interativo

O arquivo [`notebook.ipynb`](notebook.ipynb) apresenta o fluxo passo a passo utilizando os módulos de `src/` para testes e análises exploratórias locais. Configure o `.env`, instale as dependências e selecione o kernel do ambiente virtual `.venv`.

## Testes

```bash
python -m unittest discover -s tests -v
```

## Estrutura

```text
.
|-- api/
|   |-- __init__.py
|   `-- index.py               # API FastAPI (Vercel Python Function)
|-- public/
|   |-- index.html             # Interface web estática (Vercel CDN)
|   |-- styles.css             # Estilos da interface
|   `-- app.js                 # Lógica do cliente e consumo da API
|-- vercel.json                # Rewrites /api/* e configuração da Function
|-- main.py                    # CLI para processamento local/em lote
|-- notebook.ipynb             # Notebook interativo do fluxo de extração
|-- requirements.txt           # Dependências da aplicação
|-- src/
|   |-- extractor.py
|   |-- llm.py
|   |-- parser.py
|   |-- prompts.py
|   |-- schema.py
|   |-- service.py
|   `-- storage.py
|-- tests/
|   |-- test_extractor.py
|   `-- test_parser.py
`-- .env.example
```

## Privacidade e uso responsável

Documentos jurídicos podem conter dados pessoais, sensíveis e informações protegidas por sigilo profissional ou segredo de justiça. Ao utilizar a aplicação (via interface web, CLI ou notebook), **o texto extraído dos PDFs é enviado diretamente à API do provedor de IA selecionado (Gemini, Mistral ou Groq)** para análise e estruturação.

Antes de processar documentos:

- **Autorização de uso:** utilize o projeto apenas em documentos para os quais você possua autorização legal, contratual ou consentimento adequado para envio a serviços externos de IA, avaliando anonimização prévia quando necessário.
- **Políticas de retenção e privacidade:** consulte os termos de uso e as políticas de retenção, registro (*logging*) e eventual uso para treinamento de modelos do provedor escolhido (Gemini, Mistral ou Groq), pois regras podem variar conforme o plano (gratuito vs. pago/corporativo) e a região.
- **Controle de versão e segredos:** mantenha PDFs, arquivos em `resultados/`, JSONs gerados e chaves de API (`.env`) fora do controle de versão. Na interface web, a chave permanece no campo do navegador até ser limpa ou a página ser fechada; ela é enviada ao servidor para chamar o provedor escolhido e não é persistida pelo servidor.
- **Validação profissional:** as informações extraídas por IA podem conter imprecisões e devem ser revisadas e validadas por um profissional habilitado antes de qualquer uso jurídico ou decisório.
