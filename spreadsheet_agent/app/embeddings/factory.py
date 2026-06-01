"""Embedding factory: OpenAI or Amazon Bedrock Titan."""

import logging

from spreadsheet_agent.app import config

logger = logging.getLogger(__name__)

_BATCH_SIZE = 100


def embed_texts(texts: list[str], batch_size: int = _BATCH_SIZE) -> list[list[float]]:
    if not texts:
        return []

    provider = config.EMBEDDING_PROVIDER
    model = config.EMBEDDING_MODEL

    if provider == "bedrock":
        return _embed_bedrock(texts, model, batch_size)
    if provider == "openai":
        return _embed_openai(texts, model, batch_size)

    raise ValueError(
        f"Unsupported EMBEDDING_PROVIDER: {provider!r} (use openai or bedrock)"
    )


def _embed_openai(
    texts: list[str], model: str, batch_size: int
) -> list[list[float]]:
    from openai import OpenAI

    client = OpenAI()
    all_embeddings: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        resp = client.embeddings.create(model=model, input=batch)
        all_embeddings.extend(item.embedding for item in resp.data)
    return all_embeddings


def _embed_bedrock(
    texts: list[str], model: str, batch_size: int
) -> list[list[float]]:
    from langchain_aws import BedrockEmbeddings

    embeddings = BedrockEmbeddings(
        model_id=model,
        region_name=config.AWS_REGION,
    )
    all_embeddings: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        all_embeddings.extend(embeddings.embed_documents(batch))
    return all_embeddings
