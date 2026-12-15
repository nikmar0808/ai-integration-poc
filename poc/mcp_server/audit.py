"""Audit trail: one JSON line per decision the MCP server makes, allowed or denied.

An auditor must be able to answer "which agent did what, when, on whose behalf, and was it allowed"
without reading code. Lines go to logs/audit.jsonl (AUDIT_LOG overrides the path).
"""
import json
import os
import time
from pathlib import Path


class AuditLog:
    def __init__(self, path: str | None = None):
        self.path = Path(path or os.environ.get("AUDIT_LOG", "logs/audit.jsonl"))

    def write(self, event: str, **fields) -> dict:
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, **fields}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:   # append: earlier lines are never rewritten
            f.write(json.dumps(entry, ensure_ascii=True) + "\n")
        return entry

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line]
