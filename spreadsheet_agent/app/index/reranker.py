import logging
from typing import Any

from langchain_core.documents import Document

from spreadsheet_agent.app import config

logger = logging.getLogger(__name__)


class BedrockChunkReranker:
    """Rerank Chroma candidates with Amazon Bedrock rerank API."""

    def __init__(self) -> None:
        self._compressor = None

    def _get_compressor(self):
        if self._compressor is None:
            from langchain_aws import BedrockRerank

            if not config.BEDROCK_RERANK_MODEL_ARN:
                raise ValueError("BEDROCK_RERANK_MODEL_ARN is not set")
            self._compressor = BedrockRerank(
                model_arn=config.BEDROCK_RERANK_MODEL_ARN,
                region_name=config.AWS_REGION,
            )
        return self._compressor

    def rerank(
        self,
        query: str,
        candidates: list[tuple[str, float, str]],
        top_n: int,
    ) -> list[tuple[str, float]]:
        if not candidates:
            return []

        compressor = self._get_compressor()
        compressor.top_n = top_n

        docs = [
            Document(
                page_content=text,
                metadata={"chunk_id": chunk_id, "vector_score": score},
            )
            for chunk_id, score, text in candidates
        ]
        compressed = compressor.compress_documents(docs, query)
        results: list[tuple[str, float]] = []
        for doc in compressed:
            chunk_id = doc.metadata.get("chunk_id")
            if not chunk_id:
                continue
            rerank_score = doc.metadata.get("relevance_score")
            if rerank_score is None:
                rerank_score = doc.metadata.get("relevanceScore")
            score = float(rerank_score) if rerank_score is not None else 0.0
            results.append((str(chunk_id), score))
        return results


def rerank_candidates(
    query: str,
    candidates: list[tuple[str, float, str]],
    top_k: int,
) -> list[tuple[str, float]]:
    """Rerank if enabled; otherwise return vector scores truncated to top_k."""
    if not candidates:
        return []

    if not config.RERANK_ENABLED:
        return [(cid, score) for cid, score, _ in candidates[:top_k]]

    if not config.BEDROCK_RERANK_MODEL_ARN:
        logger.warning(
            "RERANK_ENABLED but BEDROCK_RERANK_MODEL_ARN unset; using vector order"
        )
        return [(cid, score) for cid, score, _ in candidates[:top_k]]

    try:
        reranker = BedrockChunkReranker()
        return reranker.rerank(query, candidates, top_n=top_k)
    except Exception as e:
        logger.warning("Bedrock rerank failed (%s); using vector order", e)
        return [(cid, score) for cid, score, _ in candidates[:top_k]]
