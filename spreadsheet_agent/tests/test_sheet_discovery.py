from pathlib import Path
from unittest.mock import patch

import pytest

from spreadsheet_agent.app.graph.sheet_discovery import resolve_sheet_resolution
from spreadsheet_agent.app.index.artifact_store import ArtifactStore
from spreadsheet_agent.app.index.sheet_catalog import load_or_build_catalog

OUT = Path(__file__).resolve().parents[2] / "out"


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_resolve_dashboard_structure_count():
    store = ArtifactStore(OUT)
    catalog = load_or_build_catalog(store)
    state = {
        "query": "How many tables are there on the Dashboard?",
        "filters": {},
        "intent_analysis": {
            "goal": "structure_count",
            "block_type": "table",
            "needs_clarification": False,
        },
    }
    out = resolve_sheet_resolution(state, store, None, catalog)
    sr = out["sheet_resolution"]
    assert sr["scope"] == "single"
    assert sr["primary_sheet"] == "Dashboard"
    assert sr["candidate_sheets"][0]["sheet_name"] == "Dashboard"


def test_structure_count_not_workbook_metric():
    from spreadsheet_agent.app.graph.query_extract import is_workbook_metric_query

    q = "How many tables are there on the Dashboard?"
    assert not is_workbook_metric_query(q)


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_retrieval_sheet_votes():
    from spreadsheet_agent.app.graph.sheet_discovery import _retrieval_sheet_votes
    from spreadsheet_agent.app.index.chroma_index import ChromaIndex
    from spreadsheet_agent.app.index.retriever import Retriever

    store = ArtifactStore(OUT)
    index = ChromaIndex(store, persist_dir=OUT / ".chroma_test_discovery_votes")

    def fake_search(query, top_k=6, **kwargs):
        chunks = store.chunks[:12]
        return [
            (c["chunk_id"], 0.9 - i * 0.02, c.get("embedding_text", ""))
            for i, c in enumerate(chunks)
        ]

    index.search = fake_search  # type: ignore[method-assign]
    index.build = lambda force=False: None  # type: ignore[method-assign]
    retriever = Retriever(store, index)
    votes = _retrieval_sheet_votes(retriever, "production summary dashboard")
    assert votes
    assert len({v["sheet_name"] for v in votes}) >= 1
