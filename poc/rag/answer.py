"""Answer a question from the manuals only, citing the chunks used.

retrieve the K nearest chunks -> put them in the prompt as numbered sources -> ask the model
for {answerable, answer, citations} through the same ask() as Stage 1 (retries, one repair,
fallback, usage log). Our own check: every citation must be one of the chunks we sent, and an
answer needs at least one; otherwise the repair call is made, quoting the problem.
"""
import json
import sys

from pydantic import BaseModel, ConfigDict, Field

from ..config import providers_in_order
from ..extract import ExtractionFailed, ask, make_client
from .embed import embed_query
from .store import Hit, connect, search

K = 4   # chunks retrieved per question; the retrieval gate measures with the same K

SYSTEM_PROMPT = (
    "You answer questions from maintenance staff at Northvale Water, a water utility. Use ONLY "
    "the numbered sources in the user message; never your own knowledge. Cite the id of every "
    "source you used. Keep the answer to at most three sentences and keep numbers exactly as "
    "written. If the sources do not contain the answer, set answerable to false, answer "
    "'Not in the manuals.' and give no citations."
)

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answerable": {"type": "boolean"},
        "answer": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answerable", "answer", "citations"],
    "additionalProperties": False,
}


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answerable: bool
    answer: str = Field(min_length=1, max_length=800)
    citations: list[str]


def build_messages(question: str, hits: list[Hit]) -> list[dict]:
    sources = "\n\n".join(f"[{h.id}]\n{h.text}" for h in hits)
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Sources:\n\n{sources}\n\nQuestion: {question}"}]


def parser(allowed_ids: set[str]):
    """The contract check for one question, as a function ask() can call."""
    def parse(text: str) -> Answer:
        a = Answer.model_validate(json.loads(text))
        unknown = [c for c in a.citations if c not in allowed_ids]
        if unknown:
            raise ValueError(f"citations {unknown} are not among the source ids {sorted(allowed_ids)}")
        if a.answerable and not a.citations:
            raise ValueError("an answerable question needs at least one citation")
        return a
    return parse


def answer(question: str, hits: list[Hit], providers, client_factory=make_client, sleep=None) -> Answer:
    kwargs = {"client_factory": client_factory}
    if sleep is not None:
        kwargs["sleep"] = sleep
    return ask(build_messages(question, hits), providers, "cited_answer", ANSWER_SCHEMA,
               parser({h.id for h in hits}), **kwargs)


def retrieve(conn, question: str, k: int = K) -> list[Hit]:
    return search(conn, embed_query(question), k)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # model text on a Windows console
    question = " ".join(sys.argv[1:])
    if not question:
        print('usage: python -m poc.rag.answer "question"', file=sys.stderr)
        return 2
    with connect() as conn:
        hits = retrieve(conn, question)
    for h in hits:
        print(f"  retrieved {h.id}  (distance {h.distance:.3f})")
    try:
        a = answer(question, hits, providers_in_order())
    except ExtractionFailed as err:
        print(f"FAILED: {err}", file=sys.stderr)
        return 1
    print(a.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
