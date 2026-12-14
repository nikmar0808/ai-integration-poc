"""Append one JSON line per model call: the cost and audit trail."""
import json
from datetime import datetime, timezone
from pathlib import Path

LOG_PATH = Path("logs/usage.jsonl")


def log_call(record: dict, path: Path = LOG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": datetime.now(timezone.utc).isoformat(), **record}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
