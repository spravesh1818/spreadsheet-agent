from pathlib import Path

import pytest

from spreadsheet_agent.app.index.artifact_store import ArtifactStore

OUT = Path(__file__).resolve().parents[2] / "out"


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_artifact_store_loads():
    store = ArtifactStore(OUT)
    assert store.workbook_meta
    assert len(store.chunks) > 0
    assert len(store.blocks_by_id) > 0
    chunk = store.chunks[0]
    bid = chunk["block_id"]
    assert store.get_block(bid) is not None
