from pathlib import Path

import pytest

from spreadsheet_agent.app.graph.build_graph import run_query

OUT = Path(__file__).resolve().parents[2] / "out"


def _mock_init(artifacts_dir, rebuild_index=False):
    from spreadsheet_agent.app.graph import build_graph, nodes
    from spreadsheet_agent.app.index.artifact_store import ArtifactStore
    from spreadsheet_agent.app.index.chroma_index import ChromaIndex
    from spreadsheet_agent.app.index.retriever import Retriever

    from spreadsheet_agent.app.index.sheet_catalog import load_or_build_catalog

    store = ArtifactStore(artifacts_dir)
    catalog = load_or_build_catalog(store)
    index = ChromaIndex(store, persist_dir=artifacts_dir / ".chroma_test_e2e")

    def fake_search(query, top_k=6, **kwargs):
        chunks = store.chunks[:top_k]
        return [
            (c["chunk_id"], 0.9 - i * 0.01, f"text {c['chunk_id']}")
            for i, c in enumerate(chunks)
        ]

    index.search = fake_search  # type: ignore[method-assign]
    index.build = lambda force=False: None  # type: ignore[method-assign]
    retriever = Retriever(store, index)
    build_graph._store = store
    build_graph._retriever = retriever
    build_graph._graph = None
    nodes.configure(store, retriever, catalog)


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_how_many_tables_e2e():
    _mock_init(OUT)
    query = "How many tables are there on the Dashboard?"
    result = run_query(query)
    assert "11" in result["answer"]
    assert "table" in result["answer"].lower()
    plan = result.get("plan") or []
    if plan:
        assert plan[0]["action"] == "count_blocks"
