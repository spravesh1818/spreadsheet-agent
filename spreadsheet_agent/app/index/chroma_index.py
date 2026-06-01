import logging
from pathlib import Path
from typing import Any

import chromadb

from spreadsheet_agent.app import config
from spreadsheet_agent.app.embeddings.factory import embed_texts

logger = logging.getLogger(__name__)


def chunk_text(chunk: dict[str, Any]) -> str:
    meta = chunk.get("metadata") or {}
    prefix = " | ".join(
        filter(
            None,
            [
                chunk.get("sheet_name", ""),
                chunk.get("block_type", ""),
                meta.get("domain", ""),
            ],
        )
    )
    return f"{prefix}\n{chunk.get('embedding_text', '')}".strip()


class ChromaIndex:
    """Persistent ChromaDB vector store with explicit embeddings."""

    def __init__(
        self,
        store: Any,
        persist_dir: Path | None = None,
    ):
        from spreadsheet_agent.app.index.artifact_store import ArtifactStore

        self.store: ArtifactStore = store
        self.persist_dir = Path(
            persist_dir or config.chroma_persist_dir(store.artifacts_dir)
        )
        self._collection_name = config.collection_name()
        self._client: chromadb.ClientAPI | None = None
        self._collection = None

    def _get_client(self) -> chromadb.ClientAPI:
        if self._client is None:
            self.persist_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        return self._client

    def _get_collection(self):
        if self._collection is None:
            client = self._get_client()
            self._collection = client.get_or_create_collection(
                name=self._collection_name,
                metadata={
                    "embedding_provider": config.EMBEDDING_PROVIDER,
                    "embedding_model": config.EMBEDDING_MODEL,
                },
            )
        return self._collection

    def _hash_path(self) -> Path:
        return self.persist_dir / f"source_hash_{self._collection_name}.txt"

    def _is_current(self, current_hash: str) -> bool:
        path = self._hash_path()
        if not path.exists():
            return False
        if path.read_text(encoding="utf-8").strip() != current_hash:
            return False
        coll = self._get_collection()
        return coll.count() > 0

    def build(self, force: bool = False) -> None:
        current_hash = self.store.source_mtime_hash()
        if not force and self._is_current(current_hash):
            logger.info(
                "Loaded Chroma index (%d vectors) from %s",
                self._get_collection().count(),
                self.persist_dir,
            )
            return

        if not self.store.chunks:
            raise ValueError("No retrieval chunks to index")

        client = self._get_client()
        try:
            client.delete_collection(self._collection_name)
        except Exception:
            pass
        self._collection = None
        coll = self._get_collection()

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, str]] = []

        for chunk in self.store.chunks:
            meta = chunk.get("metadata") or {}
            ids.append(chunk["chunk_id"])
            documents.append(chunk_text(chunk))
            metadatas.append(
                {
                    "sheet_name": str(chunk.get("sheet_name", "")),
                    "block_type": str(chunk.get("block_type", "")),
                    "block_id": str(chunk.get("block_id", "")),
                    "domain": str(meta.get("domain", "")),
                }
            )

        embeddings = embed_texts(documents)
        batch_size = 100
        for i in range(0, len(ids), batch_size):
            coll.add(
                ids=ids[i : i + batch_size],
                documents=documents[i : i + batch_size],
                embeddings=embeddings[i : i + batch_size],
                metadatas=metadatas[i : i + batch_size],
            )

        self._hash_path().write_text(current_hash, encoding="utf-8")
        logger.info("Built Chroma index (%d vectors)", len(ids))

    def count(self) -> int:
        return self._get_collection().count()

    def _build_where(
        self,
        sheet_name: str | None,
        block_type: str | None,
    ) -> dict[str, Any] | None:
        clauses: list[dict[str, Any]] = []
        if sheet_name:
            clauses.append({"sheet_name": sheet_name})
        if block_type:
            clauses.append({"block_type": block_type})
        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    def search(
        self,
        query: str,
        top_k: int = 6,
        sheet_name: str | None = None,
        block_type: str | None = None,
        strict_sheet_filter: bool = False,
        candidate_k: int | None = None,
    ) -> list[tuple[str, float, str]]:
        """Return (chunk_id, score, document_text) ordered by vector similarity."""
        coll = self._get_collection()
        if coll.count() == 0:
            raise RuntimeError("Index not built; call build() first")

        n_candidates = candidate_k or config.RERANK_CANDIDATE_K
        n_candidates = max(n_candidates, top_k)

        query_embedding = embed_texts([query])[0]
        where = self._build_where(sheet_name, block_type)

        def _query(where_filter: dict[str, Any] | None) -> dict[str, Any]:
            kwargs: dict[str, Any] = {
                "query_embeddings": [query_embedding],
                "n_results": min(n_candidates, coll.count()),
                "include": ["documents", "distances", "metadatas"],
            }
            if where_filter is not None:
                kwargs["where"] = where_filter
            return coll.query(**kwargs)

        result = _query(where)
        ids = (result.get("ids") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]

        hits: list[tuple[str, float, str]] = []
        seen: set[str] = set()
        for cid, dist, doc in zip(ids, distances, documents):
            if cid in seen:
                continue
            seen.add(cid)
            score = 1.0 / (1.0 + float(dist)) if dist is not None else 0.0
            hits.append((cid, score, doc or ""))

        if (
            len(hits) < top_k
            and not (strict_sheet_filter and sheet_name)
            and where is not None
        ):
            result_all = _query(None)
            all_ids = (result_all.get("ids") or [[]])[0]
            all_distances = (result_all.get("distances") or [[]])[0]
            all_docs = (result_all.get("documents") or [[]])[0]
            for cid, dist, doc in zip(all_ids, all_distances, all_docs):
                if cid in seen:
                    continue
                seen.add(cid)
                score = 1.0 / (1.0 + float(dist)) if dist is not None else 0.0
                hits.append((cid, score, doc or ""))
                if len(hits) >= n_candidates:
                    break

        return hits[:n_candidates]
