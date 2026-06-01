"""Environment-driven configuration for the spreadsheet agent."""

import hashlib
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# LLM
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "openai").strip().lower()
ROUTER_MODEL = os.environ.get("ROUTER_MODEL", "gpt-4o-mini")
ANSWER_MODEL = os.environ.get("ANSWER_MODEL", "gpt-4o-mini")

# Embeddings
EMBEDDING_PROVIDER = os.environ.get("EMBEDDING_PROVIDER", "openai").strip().lower()
EMBEDDING_MODEL = os.environ.get(
    "EMBEDDING_MODEL",
    "text-embedding-3-small"
    if EMBEDDING_PROVIDER == "openai"
    else "amazon.titan-embed-text-v2:0",
)

# AWS / Bedrock
AWS_REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
BEDROCK_RERANK_MODEL_ARN = os.environ.get("BEDROCK_RERANK_MODEL_ARN", "")
RERANK_ENABLED = os.environ.get("RERANK_ENABLED", "true").strip().lower() in (
    "1",
    "true",
    "yes",
)
RERANK_CANDIDATE_K = int(os.environ.get("RERANK_CANDIDATE_K", "24"))

# Chroma
ARTIFACTS_DIR = Path(os.environ.get("ARTIFACTS_DIR", "./out"))
CHROMA_PERSIST_DIR = os.environ.get("CHROMA_PERSIST_DIR", "")

# Agent API
AGENT_API_KEY = os.environ.get("AGENT_API_KEY", "")

# LangSmith tracing
LANGSMITH_TRACING = os.environ.get("LANGSMITH_TRACING", "").strip().lower() in (
    "1",
    "true",
    "yes",
) or os.environ.get("LANGCHAIN_TRACING_V2", "").strip().lower() in ("1", "true", "yes")
LANGSMITH_API_KEY = os.environ.get("LANGSMITH_API_KEY") or os.environ.get(
    "LANGCHAIN_API_KEY", ""
)
LANGSMITH_PROJECT = os.environ.get(
    "LANGSMITH_PROJECT", os.environ.get("LANGCHAIN_PROJECT", "excel-parser-agent")
)


def setup_tracing() -> None:
    """Enable LangSmith tracing when configured via environment."""
    if not LANGSMITH_TRACING:
        return
    os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
    if LANGSMITH_API_KEY:
        os.environ.setdefault("LANGCHAIN_API_KEY", LANGSMITH_API_KEY)
    if LANGSMITH_PROJECT:
        os.environ.setdefault("LANGCHAIN_PROJECT", LANGSMITH_PROJECT)


def chroma_persist_dir(artifacts_dir: Path | None = None) -> Path:
    if CHROMA_PERSIST_DIR:
        return Path(CHROMA_PERSIST_DIR)
    base = artifacts_dir or ARTIFACTS_DIR
    return Path(base) / ".chroma"


def collection_name() -> str:
    """Stable collection name keyed by embedding provider + model."""
    key = f"{EMBEDDING_PROVIDER}:{EMBEDDING_MODEL}"
    suffix = hashlib.sha256(key.encode()).hexdigest()[:8]
    return f"chunks_{suffix}"
