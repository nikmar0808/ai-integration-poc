"""Offline tests: a fake model stands in for Groq and Gemini.

They prove the retry, repair and fallback logic without any API key,
network or cost, so they can run in CI on every change.
"""
import json
from types import SimpleNamespace

import httpx2  # the HTTP library the openai SDK uses; needed to fake errors
import openai
import pytest

from poc import extract as ex
from poc.config import Provider

GOOD = {"asset_id": "P-104", "failure_code": "BEARING", "priority": 2,
        "shutdown_required": True,
        "summary": "Pump P-104 tripped overnight with a hot, noisy bearing."}


def provider(name):
    return Provider(name, "http://127.0.0.1:9", "test-key", f"{name}-model",
                    0.10, 0.50)


def answer(payload):
    """Shape of a chat completion, reduced to the fields the code reads."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(prompt_tokens=200, completion_tokens=50))


def http_error(cls, status, headers=None):
    req = httpx2.Request("POST", "http://127.0.0.1:9/chat/completions")
    resp = httpx2.Response(status, request=req, headers=headers or {})
    return cls(f"HTTP {status}", response=resp, body=None)


class FakeClient:
    """Plays back a script: each item is an answer to return or an error to raise."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def logs(monkeypatch):
    """Capture usage-log lines in memory instead of writing a file."""
    lines = []
    monkeypatch.setattr(ex, "log_call", lines.append)
    return lines


def run(scripts, logs):
    clients = {name: FakeClient(s) for name, s in scripts.items()}
    sleeps = []
    result = ex.extract("P-104 tripped, bearing hot",
                        [provider(n) for n in scripts],
                        client_factory=lambda p: clients[p.name],
                        sleep=sleeps.append)
    return result, clients, sleeps


def test_happy_path_logs_tokens_and_cost(logs):
    result, clients, _ = run({"groq": [answer(GOOD)]}, logs)
    assert result.asset_id == "P-104"
    assert clients["groq"].calls == 1
    assert logs[-1]["tokens_in"] == 200
    assert logs[-1]["usd_notional"] == pytest.approx(200 / 1e6 * 0.10 + 50 / 1e6 * 0.50)


def test_rate_limit_is_retried_using_retry_after(logs):
    err = http_error(openai.RateLimitError, 429, {"retry-after": "7"})
    result, clients, sleeps = run({"groq": [err, answer(GOOD)]}, logs)
    assert result.priority == 2
    assert clients["groq"].calls == 2
    assert 7 <= sleeps[0] <= 7.5  # header value plus jitter


def test_invalid_answer_gets_one_repair(logs):
    bad = dict(GOOD, priority=9)  # breaks the contract (1 to 4)
    result, clients, _ = run({"groq": [answer(bad), answer(GOOD)]}, logs)
    assert result.priority == 2
    assert clients["groq"].calls == 2
    assert any(line.get("outcome") == "invalid" for line in logs)


def test_falls_back_to_gemini_when_groq_keeps_failing(logs):
    down = [http_error(openai.InternalServerError, 503) for _ in range(3)]
    result, clients, sleeps = run({"groq": down, "gemini": [answer(GOOD)]}, logs)
    assert result.asset_id == "P-104"
    assert clients["groq"].calls == 3        # all attempts used
    assert len(sleeps) == 2                  # back-off between them
    assert clients["gemini"].calls == 1


def test_auth_error_is_not_retried(logs):
    err = http_error(openai.AuthenticationError, 401)
    _, clients, _ = run({"groq": [err], "gemini": [answer(GOOD)]}, logs)
    assert clients["groq"].calls == 1        # no point retrying a bad key


def test_raises_when_every_provider_fails(logs):
    with pytest.raises(ex.ExtractionFailed):
        run({"groq": [answer("not json"), answer("still not json")]}, logs)
