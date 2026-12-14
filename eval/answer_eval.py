"""ADVISORY answer evaluation (CI job answer-eval; never blocks a merge).

For each golden question: retrieve, answer with the providers of Stage 1 (Groq, then Gemini),
then let a judge model score the answer with DeepEval:
  Correctness (GEval)  - does the answer state the expected facts, without contradicting them?
  Faithfulness         - is every claim in the answer supported by the retrieved chunks?
Unanswerable questions are checked without a judge: the answer must say answerable = false.
The judge is Gemini through its OpenAI-compatible endpoint (DeepEval's LocalModel), so a
different model family grades Groq's answers.

Run:  python eval/answer_eval.py [--limit N]   (needs .env keys, the table, requirements-eval.txt)
Model calls: 1 answer + about 4 judge calls per question. Round 1 of the pre-check hit Gemini's
free-tier rate limit (429) after about 10 judge calls in 30 s, so the script pauses between
questions (--pause, default 15 s) and records a failed metric as "error" instead of stopping.
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so "poc" imports when run as a script

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")  # DeepEval reports usage unless told not to

from deepeval.metrics import FaithfulnessMetric, GEval  # noqa: E402
from deepeval.models import LocalModel  # noqa: E402
from deepeval.test_case import LLMTestCase, SingleTurnParams  # noqa: E402

from poc.config import load_dotenv, providers_in_order  # noqa: E402
from poc.extract import ExtractionFailed  # noqa: E402
from poc.rag.answer import answer, retrieve  # noqa: E402
from poc.rag.retrieval_eval import load_golden  # noqa: E402
from poc.rag.store import connect  # noqa: E402


def judge() -> LocalModel:
    return LocalModel(model=os.environ["GEMINI_MODEL"], api_key=os.environ["GEMINI_API_KEY"],
                      base_url=os.environ["GEMINI_BASE_URL"], temperature=0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="only the first N questions")
    ap.add_argument("--pause", type=float, default=15, help="seconds between questions (rate limits)")
    args = ap.parse_args()
    # Model answers can contain characters (such as a narrow no-break space) that the Windows console's
    # code page cannot show; round 2 of the pre-check crashed on one. UTF-8 output avoids that.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    load_dotenv()
    model = judge()
    correctness = GEval(
        name="Correctness",
        criteria=("Does the actual output state the facts of the expected output, with the same numbers, "
                  "and without contradicting it? Extra correct detail is fine."),
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT,
                           SingleTurnParams.EXPECTED_OUTPUT],
        model=model, threshold=0.6, async_mode=False)
    faithfulness = FaithfulnessMetric(model=model, threshold=0.7, async_mode=False,
                                      include_reason=False)  # the reason costs one more judge call

    golden = load_golden()[: args.limit or None]
    providers = providers_in_order()
    lines, scores = [], {"Correctness": [], "Faithfulness": []}
    with connect() as conn:
        for n, g in enumerate(golden):
            if n:
                time.sleep(args.pause)
            started = time.perf_counter()
            hits = retrieve(conn, g["question"])
            try:
                a = answer(g["question"], hits, providers)
            except ExtractionFailed as err:
                lines.append(f"| {g['id']} | FAILED: {err} | | |")
                continue
            if not g["answerable"]:
                ok = "pass" if not a.answerable else "FAIL (answered)"
                lines.append(f"| {g['id']} | refusal {ok} | - | - |")
                continue
            case = LLMTestCase(input=g["question"], actual_output=a.answer,
                               expected_output=g["expected_answer"],
                               retrieval_context=[h.text for h in hits])
            row = []
            for metric in (correctness, faithfulness):
                try:
                    metric.measure(case, _show_indicator=False)
                except Exception as err:  # noqa: BLE001 - advisory: note it and carry on
                    row.append(f"error ({type(err).__name__})")
                    continue
                scores["Correctness" if metric is correctness else "Faithfulness"].append(metric.score)
                row.append(f"{metric.score:.2f}")
            lines.append(f"| {g['id']} | {a.answer[:70]} | {row[0]} | {row[1]} |")
            print(f"{g['id']} correctness {row[0]} faithfulness {row[1]} "
                  f"({time.perf_counter() - started:.1f} s)", flush=True)

    mean = {k: round(sum(v) / len(v), 3) if v else None for k, v in scores.items()}
    report = ["| id | answer (start) | correctness | faithfulness |", "|---|---|---|---|", *lines,
              "", f"Mean correctness {mean['Correctness']}, mean faithfulness {mean['Faithfulness']}"]
    print("\n".join(report))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:  # shown on the run's page in GitHub
        Path(summary).write_text("## Answer evaluation (advisory)\n\n" + "\n".join(report) + "\n", encoding="utf-8")
    return 0  # advisory: never fails the job on scores


if __name__ == "__main__":
    raise SystemExit(main())
