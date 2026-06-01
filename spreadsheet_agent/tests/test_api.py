from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

OUT = Path(__file__).resolve().parents[2] / "out"


def _mock_init(artifacts_dir, rebuild_index=False):
    from spreadsheet_agent.app.graph import build_graph, nodes
    from spreadsheet_agent.app.index.artifact_store import ArtifactStore
    from spreadsheet_agent.app.index.chroma_index import ChromaIndex
    from spreadsheet_agent.app.index.retriever import Retriever

    from spreadsheet_agent.app.index.sheet_catalog import load_or_build_catalog

    store = ArtifactStore(artifacts_dir)
    catalog = load_or_build_catalog(store)
    index = ChromaIndex(store, persist_dir=artifacts_dir / ".chroma_test_api")

    def fake_search(query, top_k=6, **kwargs):
        chunks = store.chunks[:top_k]
        return [
            (c["chunk_id"], 0.9, f"text {c['chunk_id']}")
            for c in chunks
        ]

    index.search = fake_search  # type: ignore[method-assign]
    index.build = lambda force=False: None  # type: ignore[method-assign]
    index.count = lambda: len(store.chunks)  # type: ignore[method-assign]
    retriever = Retriever(store, index)
    build_graph._store = store
    build_graph._retriever = retriever
    build_graph._graph = None
    nodes.configure(store, retriever, catalog)
    return store, retriever


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_health_endpoint():
    with patch("spreadsheet_agent.app.api.server.ARTIFACTS_DIR", OUT):
        with patch(
            "spreadsheet_agent.app.api.server.init_artifacts",
            side_effect=lambda d, rebuild_index=False: _mock_init(d, rebuild_index),
        ):
            from spreadsheet_agent.app.api.server import app

            with TestClient(app) as client:
                r = client.get("/health")
                assert r.status_code == 200
                data = r.json()
                assert data["status"] == "ok"
                assert data["chunk_count"] > 0
                assert data["chroma_count"] > 0
