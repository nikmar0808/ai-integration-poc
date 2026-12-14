"""The retrieval score: does the right manual section come back for each golden question?

No model is called, so the score is the same on every run with the same manuals, chunking and
embedding model; that is what makes it fit to block a merge. For each answerable question:
  rank = position (1..K) of the first retrieved chunk from an expected section, or none
  recall@K = share of questions with a rank;  MRR = mean of 1/rank (0 when none)
Run: python -m poc.rag.retrieval_eval   (needs the table built by poc.rag.ingest)
"""
import json
from pathlib import Path

from .answer import K, retrieve
from .store import connect

GOLDEN = Path("eval/golden.jsonl")
THRESHOLDS = Path("eval/thresholds.json")


def load_golden(path: Path = GOLDEN) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def score(conn, golden: list[dict], k: int = K) -> dict:
    rows = []
    for g in (g for g in golden if g["answerable"]):
        keys = [h.section_key for h in retrieve(conn, g["question"], k)]
        rank = next((i for i, key in enumerate(keys, 1) if key in g["expected_sections"]), None)
        rows.append({"id": g["id"], "rank": rank, "top": keys[0]})
    n = len(rows)
    return {"questions": n,
            f"recall_at_{k}": round(sum(r["rank"] is not None for r in rows) / n, 3),
            "mrr": round(sum(1 / r["rank"] for r in rows if r["rank"]) / n, 3),
            "rows": rows}


def main() -> None:
    with connect() as conn:
        result = score(conn, load_golden())
    for r in result["rows"]:
        print(f"  {r['id']}  rank {r['rank'] or '-'}  top {r['top']}")
    print(f"questions {result['questions']}  recall_at_{K} {result[f'recall_at_{K}']}  mrr {result['mrr']}")
    print(f"thresholds {json.loads(THRESHOLDS.read_text())}")


if __name__ == "__main__":
    main()
