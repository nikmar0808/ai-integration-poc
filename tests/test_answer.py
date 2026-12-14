"""Offline tests of the cited answer: a fake model, fake retrieved chunks."""
import pytest

from poc.extract import ExtractionFailed
from poc.rag.answer import answer, build_messages
from poc.rag.store import Hit
from tests.test_extract import FakeClient, answer as reply, provider

HITS = [Hit("pump-p100#bearing-overheating-1", "pump-p100#bearing-overheating", "... above 85 C stop ...", 0.2),
        Hit("pump-p100#vibration-limits-1", "pump-p100#vibration-limits", "... 7.1 mm/s ...", 0.3)]
GOOD = {"answerable": True, "answer": "No. Above 85 C it must be stopped.",
        "citations": ["pump-p100#bearing-overheating-1"]}


def run(script, providers=("groq",)):
    clients = {name: FakeClient(script) for name in providers}
    result = answer("Bearing at 88 C?", HITS, [provider(n) for n in providers],
                    client_factory=lambda p: clients[p.name], sleep=lambda s: None)
    return result, clients


def test_sources_are_numbered_by_chunk_id_in_the_prompt():
    user = build_messages("q?", HITS)[1]["content"]
    assert "[pump-p100#bearing-overheating-1]" in user and user.endswith("Question: q?")


def test_cited_answer_is_returned():
    result, _ = run([reply(GOOD)])
    assert result.citations == ["pump-p100#bearing-overheating-1"]


def test_citation_not_retrieved_gets_one_repair():
    invented = dict(GOOD, citations=["pump-p100#made-up-1"])
    result, clients = run([reply(invented), reply(GOOD)])
    assert clients["groq"].calls == 2 and result == result.model_validate(GOOD)


def test_answer_without_citation_is_rejected_twice_then_fails():
    bare = dict(GOOD, citations=[])
    with pytest.raises(ExtractionFailed):
        run([reply(bare), reply(bare)])


def test_unanswerable_needs_no_citation():
    result, _ = run([reply({"answerable": False, "answer": "Not in the manuals.", "citations": []})])
    assert result.answerable is False
