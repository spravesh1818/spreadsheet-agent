# spreadsheet-agent

Private LangGraph agent for natural-language Q&A over workbooks compiled by **[excel-parser](../excel-parser)** (`spreadsheet_engine`).

## Prerequisites

1. Install **excel-parser** (sibling repo or PyPI):

```bash
# Local development (default in pyproject via uv path source)
cd ../excel-parser && uv sync --extra dev

cd ../spreadsheet-agent
uv sync --extra dev
```

2. Compile a workbook:

```bash
uv run spreadsheet-engine compile spreadsheet_agent/tests/fixtures/input_1.xlsx \
  --out ./out --all-sheets
```

Or use any path: `spreadsheet-engine compile /path/to/workbook.xlsx --out ./out`

3. Copy `.env.example` to `.env` and configure keys.

## Configuration

| Variable | Purpose |
|----------|---------|
| `LLM_PROVIDER` | `openai` (default) or `bedrock` |
| `ROUTER_MODEL` / `ANSWER_MODEL` | Model id |
| `OPENAI_API_KEY` | OpenAI / embeddings |
| `EMBEDDING_PROVIDER` | `openai` or `bedrock` |
| `BEDROCK_RERANK_MODEL_ARN` | Bedrock rerank ARN |
| `ARTIFACTS_DIR` | Default `./out` |
| `LANGSMITH_*` | Optional tracing |

## CLI

```bash
uv run spreadsheet-agent --artifacts ./out rebuild-index
uv run spreadsheet-agent --artifacts ./out ask "How many tables are on the Dashboard?"
uv run spreadsheet-agent --artifacts ./out chat
```

## LangGraph Studio

```bash
uv sync --extra studio
uv run langgraph dev
```

Graph id: `spreadsheet_agent` from [`langgraph.json`](langgraph.json). Set `ARTIFACTS_DIR=./out` in `.env`.

## API

```bash
export ARTIFACTS_DIR=./out
uv run uvicorn spreadsheet_agent.app.api.server:app --reload --port 8000
```

## Tests

```bash
# Build artifacts from fixture workbook (CI does this automatically)
make artifacts

uv run pytest spreadsheet_agent/tests -q
```

## Related

- **[excel-parser](../excel-parser)** — public compiler package (`pip install excel-parser`)
