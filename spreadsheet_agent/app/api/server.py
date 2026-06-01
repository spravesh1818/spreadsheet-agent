import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from spreadsheet_agent.app.config import setup_tracing
from spreadsheet_agent.app.graph.build_graph import init_artifacts, run_query
ARTIFACTS_DIR = Path(os.environ.get("ARTIFACTS_DIR", "./out"))
_api_key = os.environ.get("AGENT_API_KEY", "")


class AskRequest(BaseModel):
    query: str
    sheet: Optional[str] = None
    top_k: int = Field(default=6, ge=1, le=20)


class AskResponse(BaseModel):
    answer: str
    citations: list[dict[str, Any]]
    blocks_used: list[str]
    intent: Optional[str] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_tracing()
    init_artifacts(ARTIFACTS_DIR, rebuild_index=False)
    yield


app = FastAPI(title="Spreadsheet Query Agent", lifespan=lifespan)


def _check_auth(authorization: str | None) -> None:
    if not _api_key:
        return
    if authorization != f"Bearer {_api_key}":
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/health")
def health() -> dict[str, Any]:
    from spreadsheet_agent.app.graph.build_graph import get_retriever, get_store

    store = get_store()
    return {
        "status": "ok",
        "artifacts_dir": str(ARTIFACTS_DIR),
        "chunk_count": len(store.chunks) if store else 0,
        "sheet_count": len(store.sheet_names) if store else 0,
        "index_ready": get_retriever() is not None,
        "chroma_count": (
            get_retriever().index.count() if get_retriever() is not None else 0
        ),
    }


@app.post("/ask", response_model=AskResponse)
def ask(
    body: AskRequest,
    authorization: str | None = Header(default=None),
) -> AskResponse:
    _check_auth(authorization)
    result = run_query(body.query, sheet=body.sheet, top_k=body.top_k)
    return AskResponse(
        answer=result["answer"],
        citations=result["citations"],
        blocks_used=result["blocks_used"],
        intent=result.get("intent"),
    )


@app.post("/index/rebuild")
def rebuild_index(authorization: str | None = Header(default=None)) -> dict[str, str]:
    _check_auth(authorization)
    store, retriever = init_artifacts(ARTIFACTS_DIR, rebuild_index=True)
    return {
        "status": "rebuilt",
        "chunks": str(len(store.chunks)),
        "chroma_count": str(retriever.index.count()),
    }
