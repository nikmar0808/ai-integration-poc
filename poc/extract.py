"""Turn a fault report into a validated WorkOrderRequest.

Stage 2 split the generic part out as ask(): any prompt, any JSON schema, any parser. extract() and
poc.rag.answer both use it, so retries, repair, fallback and the usage log are written once.

Flow per provider (primary first):
  call -> (retry on 429 / 5xx / timeout) -> parse JSON -> validate
  -> if invalid, ONE repair call quoting the error -> validate again
If a provider is exhausted, move to the next. If all fail, raise.
"""
import json
import random
import time
import uuid

import openai

from .config import Provider
from .schema import RESPONSE_SCHEMA, WorkOrderRequest
from .usage import log_call

SYSTEM_PROMPT = (
    "You read fault reports written by field technicians at a water utility "
    "and turn each one into a work-order request. Answer with JSON only, "
    "matching the schema. Rules: asset_id is the asset tag in the report, in "
    "capitals (for example P-104). priority: 1 = safety risk or service "
    "loss now, 2 = likely to fail within days, 3 = needs attention this "
    "month, 4 = routine. summary: one plain sentence, at most 160 characters. "
    "Use failure_code OTHER if no code fits."
)

MAX_ATTEMPTS = 3        # per provider, for transient errors
BASE_DELAY_S = 1.0      # back-off: 1 s, 2 s, 4 s ... plus jitter
TIMEOUT_S = 30.0        # never wait for ever on a remote call


class ExtractionFailed(Exception):
    """Raised when no provider produced a valid answer."""


def make_client(p: Provider) -> openai.OpenAI:
    # max_retries=0: the SDK's own retries are switched off so that the
    # retry policy below is the only one, visible and logged.
    return openai.OpenAI(api_key=p.api_key, base_url=p.base_url,
                         timeout=TIMEOUT_S, max_retries=0)


def _is_transient(err: Exception) -> bool:
    """Worth retrying: rate limit, server error, timeout, network."""
    if isinstance(err, (openai.RateLimitError, openai.APITimeoutError,
                        openai.APIConnectionError)):
        return True
    return isinstance(err, openai.APIStatusError) and err.status_code >= 500


def _retry_after_s(err: Exception) -> float | None:
    """Honour the provider's retry-after header on a 429, if present."""
    resp = getattr(err, "response", None)
    value = resp.headers.get("retry-after") if resp is not None else None
    try:
        return float(value) if value else None
    except ValueError:
        return None


def create(client, p: Provider, run_id: str, sleep, **request):
    """One logical model call with retries and the usage log. Returns the provider's whole response.

    request holds the call's own arguments: messages plus response_format (Stages 1 and 2) or
    tools (the Stage 4 agent). Retry, back-off and logging are the same for every kind of call.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = time.perf_counter()
        try:
            resp = client.chat.completions.create(
                model=p.model,
                temperature=0,  # as repeatable as the model allows
                **request,
            )
        except Exception as err:  # noqa: BLE001 - classified below
            transient = _is_transient(err)
            log_call({"run": run_id, "provider": p.name, "model": p.model,
                      "attempt": attempt, "outcome": "error",
                      "error": type(err).__name__, "transient": transient,
                      "ms": round((time.perf_counter() - started) * 1000)})
            if not transient or attempt == MAX_ATTEMPTS:
                raise
            delay = _retry_after_s(err) or BASE_DELAY_S * 2 ** (attempt - 1)
            sleep(delay + random.uniform(0, 0.5))  # jitter avoids stampedes
            continue

        usage = resp.usage
        tin = usage.prompt_tokens if usage else 0
        tout = usage.completion_tokens if usage else 0
        log_call({"run": run_id, "provider": p.name, "model": p.model,
                  "attempt": attempt, "outcome": "ok",
                  "ms": round((time.perf_counter() - started) * 1000),
                  "tokens_in": tin, "tokens_out": tout,
                  "usd_notional": notional_usd(p, tin, tout)})
        return resp
    raise AssertionError("unreachable")


def notional_usd(p: Provider, tokens_in: int, tokens_out: int) -> float:
    """What the call would cost on the paid tier (Stage 1's habit, used by the agent's trace too)."""
    return round(tokens_in / 1e6 * p.usd_per_m_input + tokens_out / 1e6 * p.usd_per_m_output, 6)


def _call(client, p: Provider, messages: list, run_id: str, sleep,
          schema_name: str, schema: dict) -> str:
    """A structured-output call (Stages 1 and 2). Returns the raw text of the answer."""
    resp = create(client, p, run_id, sleep, messages=messages,
                  response_format={"type": "json_schema",
                                   "json_schema": {"name": schema_name, "strict": True, "schema": schema}})
    return resp.choices[0].message.content or ""


def _parse(text: str) -> WorkOrderRequest:
    return WorkOrderRequest.model_validate(json.loads(text))


def ask(messages: list, providers: list[Provider], schema_name: str, schema: dict,
        parse, client_factory=make_client, sleep=time.sleep):
    """Send messages to each provider in turn until parse() accepts an answer.

    parse(text) must return the result or raise ValueError (json.JSONDecodeError and Pydantic's
    ValidationError are both ValueErrors); its message is shown to the model in the repair call.
    """
    run_id = uuid.uuid4().hex[:8]  # ties all log lines of one request together
    failures = []
    for p in providers:
        client = client_factory(p)
        msgs = list(messages)      # a fresh copy per provider: a repair turn must not leak to the next one
        try:
            text = _call(client, p, msgs, run_id, sleep, schema_name, schema)
            try:
                return parse(text)
            except ValueError as bad:
                # One repair attempt: show the model its answer and the error.
                msgs += [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content":
                        f"That answer broke the contract: {bad}. "
                        "Reply again with corrected JSON only."},
                ]
                log_call({"run": run_id, "provider": p.name,
                          "outcome": "invalid", "detail": str(bad)[:300]})
                return parse(_call(client, p, msgs, run_id, sleep, schema_name, schema))
        except (openai.OpenAIError, ValueError) as err:
            failures.append(f"{p.name}: {type(err).__name__}")
            continue  # fall back to the next provider
    raise ExtractionFailed("; ".join(failures) or "no provider configured")


def extract(report: str, providers: list[Provider],
            client_factory=make_client, sleep=time.sleep) -> WorkOrderRequest:
    """Stage 1's entry point: a fault report in, a validated work-order request out."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": report}]
    return ask(messages, providers, "work_order_request", RESPONSE_SCHEMA, _parse,
               client_factory, sleep)
