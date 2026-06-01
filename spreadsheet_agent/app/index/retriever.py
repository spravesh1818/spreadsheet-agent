from typing import Any

from spreadsheet_agent.app.index.artifact_store import ArtifactStore
from spreadsheet_agent.app.index.chroma_index import ChromaIndex
from spreadsheet_agent.app.index.reranker import rerank_candidates


class Retriever:
    def __init__(self, store: ArtifactStore, index: ChromaIndex):
        self.store = store
        self.index = index

    def search(
        self,
        query: str,
        top_k: int = 6,
        sheet_name: str | None = None,
        block_type: str | None = None,
        strict_sheet_filter: bool = False,
    ) -> list[dict[str, Any]]:
        candidates = self.index.search(
            query,
            top_k=top_k,
            sheet_name=sheet_name,
            block_type=block_type,
            strict_sheet_filter=strict_sheet_filter,
        )
        hits = rerank_candidates(query, candidates, top_k=top_k)
        chunk_by_id = {c["chunk_id"]: c for c in self.store.chunks}
        return [
            {**chunk_by_id[cid], "score": score}
            for cid, score in hits
            if cid in chunk_by_id
        ]
