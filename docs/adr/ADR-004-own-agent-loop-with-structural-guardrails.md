# ADR-004: Our own agent loop; structural guardrails first, a classifier second; traces to Phoenix

Date: 15 December 2026. Status: accepted.

## Context
Stage 4 adds an agent that answers "why does pump P-104 keep tripping?" by calling tools: the Stage 3 MCP server
(work-order history, asset data, work-order requests) and the Stage 2 manual search. Work-order text is written
by people and can contain instructions (WO-1003 loudly, WO-0996 quietly). Agent frameworks exist, but hide the
loop that this project wants to show and to test; a model cannot be trusted to ignore injected text.

## Decision
- The loop is our own code (poc/agent/loop.py, about 200 lines), reusing Stage 1's providers and fallback and the
  Stage 3 MCP server through the official MCP client. No agent framework.
- Guarantees that do not depend on the model: tool results fenced as untrusted data; a tool allow-list; limits on
  steps (8), tokens (24,000) and writes (1 per run); every write held for a person's 'y' (deny in tests and CI);
  an answer must cite ids it has actually seen, with one repair attempt.
- An extra, best-effort layer: Llama Prompt Guard 2 (86m, on Groq) scores every tool-result string and withholds
  flagged ones. It fails open; it is known to miss quiet injections (pre-check: 0.001 for WO-0996).
- Every run, model call, tool call and guardrail decision is an OpenTelemetry span with OpenInference attributes,
  exported over OTLP to Arize Phoenix running locally (auth off, bound to 127.0.0.1 only).
- CI: offline agent tests with a fake model run in the required python-test job; real-model scenarios run in the
  advisory agent-eval job.

## Consequences
The worst a misled agent can do is propose one work order, which a person sees before it is created, and which is
then created only as WAPPR for a supervisor to approve (ADR-003). Model behaviour is measured (agent-eval) but not
gated, because it varies between runs and providers. Phoenix keeps traces locally only; production would use a
shared, access-controlled backend (for example Langfuse or a vendor OTLP endpoint) and redact sensitive text.
Tracing uses the OTLP standard, so a change of backend, or of model provider (for example AWS Bedrock), does not
change the agent code.
