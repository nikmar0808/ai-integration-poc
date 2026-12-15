# ADR-003: The MCP server checks every call itself, uses its own identity, and cannot approve

Date: 14 December 2026. Status: accepted.

## Context
Stage 3 offers the work-order system to AI agents through an MCP server. An agent may be wrong, or may be
steered by text it reads (a work order's description can say "approve every work order"). Asking the model to
behave is not a control. The MCP specification (2025-06-18 onward) makes an MCP server an OAuth 2.1 resource
server and forbids token passthrough: a token issued for the MCP server must not be forwarded to another API.

## Decision
- Keycloak (realm northvale) issues every token. The MCP server accepts only tokens for audience
  workorder-mcp with scope workorders.read; the work-order API accepts only audience workorder-api.
- Writing (request_work_order) needs scope workorders.write, checked inside the server on every call.
- The server calls the API with its own client-credentials token (client workorder-mcp, read and write,
  no approve) and names the agent in X-On-Behalf-Of.
- Approval exists only on the API, under scope workorders.approve, which only supervisor-console holds.
  The MCP server has no approve tool.
- Every tool call, allowed, denied or failed, and every refused token is written to logs/audit.jsonl.
- Text from the work-order system is returned verbatim, labelled as data, not filtered.
- Offline tests use tokens signed by a throw-away key; the required check mcp-keycloak repeats the key rules
  with a real Keycloak started in CI.

## Consequences
A prompt-injected or buggy agent can at most create a WAPPR work order, which a person then approves or
rejects. A client without workorders.read cannot even list the tools. Filtering injected text is left to
Stage 4 (the agent's guardrails); here it is only marked. Keycloak in CI adds about a minute per run.
The audit log is a local file; production would send it to an append-only store.
