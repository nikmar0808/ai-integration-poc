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
| 3 | MCP server over a mock work-order API, OAuth2, approvals, audit | planned |
| 4 | A governed agent with guardrails and tracing | planned |

Branches: `develop` takes squash-merged pull requests from `feature/*`; `main` is promoted from `develop`.
Required checks are kept as code in `scripts/set-required-checks.ps1`. Decisions are in `docs/adr`.

Try it: `python -m poc.cli "fault report"` (Stage 1); `python -m poc.rag.ingest`, then
`python -m poc.rag.answer "question"` (Stage 2, needs PostgreSQL with pgvector on 127.0.0.1:5433).
The manuals in `docs/manuals` are synthetic.
