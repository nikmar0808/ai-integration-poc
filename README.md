# ai-integration-poc

AI in integration, built the way a careful integration team would: a model called like an unreliable, metered partner
service; answers grounded in a client's documents and gated by an evaluation score in CI; legacy systems offered to AI
through an MCP server with OAuth2, approvals and audit; and a governed agent with tracing. The running example is a
fictional water utility, Northvale Water. Free tiers only; synthetic data only. Work in progress.

| Stage | What it adds | Status |
|---|---|---|
| 0 | Repository, CI secret scan, branch rules | done |
| 1 | Fault report to work-order request: schema, retries, fallback, cost log | done |
| 2 | Answers from manuals (RAG) with an evaluation gate | done |
| 3 | MCP server over a mock work-order API, OAuth2, approvals, audit | done |
| 4 | A governed agent with guardrails and tracing | done |

Branches: `develop` takes squash-merged pull requests from `feature/*`; `main` is promoted from `develop`.
Required checks are kept as code in `scripts/set-required-checks.ps1`. Decisions are in `docs/adr`.

Try it: `python -m poc.cli "fault report"` (Stage 1); `python -m poc.rag.ingest`, then
`python -m poc.rag.answer "question"` (Stage 2, needs PostgreSQL with pgvector on 127.0.0.1:5433).
Stage 3: Keycloak (realm in `keycloak/`) on 127.0.0.1:8181, then `python -m poc.workorders` (API, port 8200) and
`python -m poc.mcp_server` (MCP, http://127.0.0.1:8300/mcp); connect with MCP Inspector and a Bearer token.
Stage 4: with all of that running and Phoenix on 127.0.0.1:6006, `python -m poc.agent "Why does pump P-104 keep tripping?"`;
the agent asks before it creates a work order, and its trace appears in Phoenix (project poc7-agent).
The manuals in `docs/manuals` and the work orders in `poc/workorders/store.py` are synthetic.
