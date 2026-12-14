"""Command line: python -m poc.cli "report text"   or   --file report.txt"""
import argparse
import sys
from pathlib import Path

from .config import providers_in_order
from .extract import ExtractionFailed, extract


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # model text on a Windows console
    ap = argparse.ArgumentParser(description="Fault report -> work order")
    ap.add_argument("report", nargs="?", help="report text")
    ap.add_argument("--file", help="read the report from a text file")
    ap.add_argument("--only", choices=["groq", "gemini"],
                    help="use just one provider (for testing the fallback)")
    args = ap.parse_args()

    report = Path(args.file).read_text(encoding="utf-8-sig") if args.file \
        else args.report
    if not report:
        ap.error("give report text or --file")

    providers = providers_in_order()
    if args.only:
        providers = [p for p in providers if p.name == args.only]
    try:
        result = extract(report, providers)
    except ExtractionFailed as err:
        print(f"FAILED: {err}", file=sys.stderr)
        return 1
    print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
