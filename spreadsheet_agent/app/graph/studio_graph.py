"""LangGraph Studio entrypoint."""

from __future__ import annotations

import os
from pathlib import Path

from langchain_core.runnables import RunnableConfig

from spreadsheet_agent.app.config import setup_tracing


def make_graph(config: RunnableConfig | None = None):
    setup_tracing()
    from spreadsheet_agent.app.graph.build_graph import build_query_graph, init_artifacts

    cfg = config or {}
    configurable = cfg.get("configurable") or {}
    artifacts = Path(
        configurable.get("artifacts_dir")
        or os.environ.get("ARTIFACTS_DIR", "./out")
    )
    rebuild = configurable.get("rebuild_index", False)
    init_artifacts(artifacts, rebuild_index=bool(rebuild))
    return build_query_graph()
