from pathlib import Path

import pytest

from spreadsheet_agent.app.graph.structure import count_blocks
from spreadsheet_agent.app.index.artifact_store import ArtifactStore

OUT = Path(__file__).resolve().parents[2] / "out"


@pytest.mark.skipif(not (OUT / "artifact.json").exists(), reason="artifacts not built")
def test_count_tables_on_dashboard():
    store = ArtifactStore(OUT)
    summary = count_blocks(store, "Dashboard", block_type="table")
    assert summary["count"] == 11
    assert summary["sheet_name"] == "Dashboard"
