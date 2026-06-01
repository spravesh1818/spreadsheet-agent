import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from spreadsheet_agent.app.index.artifact_store import ArtifactStore
from spreadsheet_agent.app.index.chroma_index import ChromaIndex

OUT = Path(__file__).resolve().parents[2] / "out"
CHROMA_DIR = OUT / ".chroma_test"


@pytest.mark.skipif(not (OUT / "artifact_retrieval.jsonl").exists(), reason="artifacts not built")
def test_chroma_search_with_mock_embeddings():
    store = ArtifactStore(OUT)
    index = ChromaIndex(store, persist_dir=CHROMA_DIR)
    dim = 8

    with patch("spreadsheet_agent.app.index.chroma_index.embed_texts") as mock_embed:
        mock_embed.side_effect = lambda texts: [
            [float(i % dim == j) for j in range(dim)] for i in range(len(texts))
        ]
        index.build(force=True)

        with patch("spreadsheet_agent.app.index.chroma_index.config") as mock_cfg:
            mock_cfg.RERANK_CANDIDATE_K = 3
            hits = index.search("production table dashboard", top_k=3, candidate_k=3)
            assert len(hits) == 3
            assert all(len(h) == 3 for h in hits)

    if CHROMA_DIR.exists():
        shutil.rmtree(CHROMA_DIR, ignore_errors=True)


@pytest.mark.skipif(not (OUT / "artifact_retrieval.jsonl").exists(), reason="artifacts not built")
def test_strict_sheet_filter_no_backfill():
    strict_dir = CHROMA_DIR / "strict"
    store = ArtifactStore(OUT)
    index = ChromaIndex(store, persist_dir=strict_dir)
    dim = 8

    with patch("spreadsheet_agent.app.index.chroma_index.embed_texts") as mock_embed:
        mock_embed.side_effect = lambda texts: [
            [float(i % dim == j) for j in range(dim)] for i in range(len(texts))
        ]
        index.build(force=True)
        hits = index.search(
            "inventory item names on hand",
            top_k=6,
            sheet_name="2-10",
            strict_sheet_filter=True,
        )
        chunk_by_id = {c["chunk_id"]: c for c in store.chunks}
        for cid, _, _ in hits:
            assert chunk_by_id[cid]["sheet_name"] == "2-10"

    if strict_dir.exists():
        shutil.rmtree(strict_dir, ignore_errors=True)
