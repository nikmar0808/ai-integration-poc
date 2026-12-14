"""Summarise logs/usage.jsonl: python -m poc.usage_report"""
import json
from collections import defaultdict

from .usage import LOG_PATH


def main() -> None:
    totals = defaultdict(lambda: {"ok": 0, "errors": 0, "invalid": 0,
                                  "tokens_in": 0, "tokens_out": 0, "usd": 0.0})
    for line in LOG_PATH.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        t = totals[r["provider"]]
        if r["outcome"] == "ok":
            t["ok"] += 1
            t["tokens_in"] += r["tokens_in"]
            t["tokens_out"] += r["tokens_out"]
            t["usd"] += r["usd_notional"]
        elif r["outcome"] == "error":
            t["errors"] += 1
        else:
            t["invalid"] += 1
    print(f"{'provider':<8} {'ok':>4} {'errors':>6} {'invalid':>7} "
          f"{'tok_in':>8} {'tok_out':>8} {'usd_notional':>12}")
    for name, t in totals.items():
        print(f"{name:<8} {t['ok']:>4} {t['errors']:>6} {t['invalid']:>7} "
              f"{t['tokens_in']:>8} {t['tokens_out']:>8} {t['usd']:>12.6f}")


if __name__ == "__main__":
    main()
