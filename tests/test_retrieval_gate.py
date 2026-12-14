"""THE EVALUATION GATE (required check rag-eval): retrieval must not get worse.

Builds the table from docs/manuals, asks every answerable golden question, and fails if
recall@K or MRR falls below eval/thresholds.json. A change to the manuals, the chunking or
the embedding model that loses the right sections cannot be merged. To raise the bar after
an improvement, raise the thresholds in the same pull request.
"""
import json

import pytest

pytestmark = pytest.mark.rag


def test_retrieval_meets_thresholds():
    from poc.rag.answer import K
    from poc.rag.ingest import ingest
    from poc.rag.retrieval_eval import THRESHOLDS, load_golden, score
    from poc.rag.store import connect

    ingest()
    with connect() as conn:
        result = score(conn, load_golden())
    floor = json.loads(THRESHOLDS.read_text())
    misses = [r["id"] for r in result["rows"] if r["rank"] is None]
    print(f"recall_at_{K} {result[f'recall_at_{K}']}  mrr {result['mrr']}  misses {misses}")
    assert result[f"recall_at_{K}"] >= floor[f"recall_at_{K}"], f"recall fell; missed {misses}"
    assert result["mrr"] >= floor["mrr"], f"MRR fell: {result['mrr']} < {floor['mrr']}"
