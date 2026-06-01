from unittest.mock import MagicMock, patch

from langchain_core.documents import Document

from spreadsheet_agent.app.index.reranker import BedrockChunkReranker, rerank_candidates


def test_rerank_candidates_disabled():
    candidates = [("a", 0.9, "doc a"), ("b", 0.8, "doc b")]
    with patch("spreadsheet_agent.app.index.reranker.config") as mock_cfg:
        mock_cfg.RERANK_ENABLED = False
        result = rerank_candidates("query", candidates, top_k=1)
    assert result == [("a", 0.9)]


def test_bedrock_reranker_order():
    candidates = [
        ("low", 0.5, "less relevant"),
        ("high", 0.6, "most relevant"),
    ]
    mock_compressor = MagicMock()
    mock_compressor.compress_documents.return_value = [
        Document(page_content="most relevant", metadata={"chunk_id": "high", "relevance_score": 0.99}),
        Document(page_content="less relevant", metadata={"chunk_id": "low", "relevance_score": 0.1}),
    ]

    with patch("spreadsheet_agent.app.index.reranker.config") as mock_cfg:
        mock_cfg.BEDROCK_RERANK_MODEL_ARN = "arn:aws:bedrock:us-east-1::model/test"
        mock_cfg.AWS_REGION = "us-east-1"
        mock_cfg.RERANK_ENABLED = True
        reranker = BedrockChunkReranker()
        with patch.object(reranker, "_get_compressor", return_value=mock_compressor):
            result = reranker.rerank("query", candidates, top_n=2)
    assert result[0][0] == "high"
    assert result[0][1] == 0.99
