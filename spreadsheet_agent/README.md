# Spreadsheet Query Agent

Natural-language Q&A over compiled spreadsheet artifacts using **LangGraph**, **ChromaDB**, **Bedrock reranking**, and env-switchable LLM providers (OpenAI or Amazon Bedrock).

## Prerequisites

1. Compile a workbook:

```bash
uv run python -m spreadsheet_engine.app.main compile input_1.xlsx \
  --sheet Dashboard --out ./out --all-sheets
```

2. Copy `.env.example` to `.env` and configure keys (see [Configuration](#configuration)).

## Configuration

| Variable | Purpose |
|----------|---------|
| `LLM_PROVIDER` | `openai` (default) or `bedrock` for routing + answers |
| `ROUTER_MODEL` / `ANSWER_MODEL` | Model id (e.g. `gpt-4o-mini` or `anthropic.claude-3-5-sonnet-20241022-v2:0`) |
| `OPENAI_API_KEY` | Required when `LLM_PROVIDER=openai` or `EMBEDDING_PROVIDER=openai` |
| `EMBEDDING_PROVIDER` | `openai` or `bedrock` for Chroma vectors |
| `EMBEDDING_MODEL` | e.g. `text-embedding-3-small` or `amazon.titan-embed-text-v2:0` |
| `BEDROCK_RERANK_MODEL_ARN` | Bedrock rerank model ARN ([docs](https://docs.aws.amazon.com/bedrock/latest/userguide/rerank.html)) |
| `RERANK_ENABLED` | `true` / `false` (set `false` for vector-only retrieval in dev) |
| `RERANK_CANDIDATE_K` | Chroma candidates before rerank (default `24`) |
| `AWS_REGION` | Bedrock region |
| `CHROMA_PERSIST_DIR` | Optional; default `{artifacts}/.chroma` |
| `ARTIFACTS_DIR` | Default `./out` for API |
| `LANGSMITH_TRACING` | `true` to send traces to LangSmith |
| `LANGSMITH_API_KEY` | LangSmith API key |
| `LANGSMITH_PROJECT` | Trace project name (default `excel-parser-agent`) |

**Compare Claude vs GPT:** set `LLM_PROVIDER=bedrock` and Claude model ids, or `LLM_PROVIDER=openai` with GPT ids. Rebuild the Chroma index after changing `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL`.

## CLI

```bash
# Build Chroma vector index (persisted under out/.chroma/)
uv run python -m spreadsheet_agent.app.main --artifacts ./out rebuild-index

# Single question (--artifacts before or after subcommand)
uv run python -m spreadsheet_agent.app.main --artifacts ./out ask \
  "How many tables are on the Dashboard?"

uv run python -m spreadsheet_agent.app.main ask --artifacts ./out \
  "Where is the daily timeline?" --sheet Dashboard

# Interactive REPL
uv run python -m spreadsheet_agent.app.main --artifacts ./out chat
```

## LangGraph Studio and LangSmith

1. Compile artifacts and build the index (see above).
2. Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env` (optional).
3. Run the dev server:

```bash
uv sync --extra studio
uv run langgraph dev
```

Open the Studio UI (default API at `http://127.0.0.1:2024`). Graph id: `spreadsheet_agent` from [`langgraph.json`](../langgraph.json).

Set `ARTIFACTS_DIR=./out` in `.env` so `make_graph` loads the correct artifacts.

## API

```bash
export ARTIFACTS_DIR=./out
uv run uvicorn spreadsheet_agent.app.api.server:app --reload --port 8000
```

```bash
curl -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"query": "What tables are on the Dashboard?", "sheet": "Dashboard", "top_k": 6}'
```

- `GET /health` — chunk count, Chroma count, index status
- `POST /index/rebuild` — force re-embed and upsert into Chroma
- Optional: `AGENT_API_KEY` + `Authorization: Bearer <key>`

## Artifacts used

| File | Role |
|------|------|
| `artifact_retrieval.jsonl` | Chunk text for embedding + rerank |
| `artifact.json` | Block hydration (tables, timelines, semantics) |
| `artifact_ui.json` | Cell-level evidence for data questions |

## Agent graph (plan-execute)

1. **analyze_intent** — goal, block type, entities (SKU, measure)
2. **resolve_sheets** — sheet catalog + retrieval votes + metric probe → `sheet_resolution` (scope, candidates)
3. **create_plan** — deterministic rules or LLM planner → ordered steps
4. **orchestrator** — dispatch steps: `count_blocks`, `semantic_search`, `scan_metric`, `fetch_evidence`, …
5. **synthesize_answer** — natural language answer; metric scans list every sheet plus cross-sheet equivalence summary

### Sheet resolution

- Built at startup: `{artifacts}/.sheet_catalog.json` (block counts, headers, domains per sheet)
- Explicit names in the query use word-boundary matching
- Unscoped questions rank sheets via catalog tokens + Chroma retrieval votes
- Workbook metric questions probe matrix grids per sheet before full scan
- `sheet_resolution.scope`: `single`, `multi`, `workbook`, or `clarify`

Retrieval steps use Chroma + Bedrock rerank (`RERANK_CANDIDATE_K` candidates → `top_k`).

Re-run `rebuild-index` after re-compiling artifacts.
