# ADR-002: A deterministic retrieval gate, and an advisory answer evaluation

Date: 14 December 2026. Status: accepted.

## Context
Stage 2 answers questions from the utility's manuals (RAG). A change to the manuals, the chunking or the
embedding model can make answers worse without any test failing. Answer quality can be scored by a second
model (an "LLM judge"), but on the free tiers that needs API keys in CI, about five model calls per question,
and stays inside daily limits only for a few runs a day (Groq: 100 requests a day, seen 14 December); judged
scores also move from run to run, and pull requests from Dependabot receive no secrets.

## Decision
The required check rag-eval scores retrieval only: for 20 golden questions, is a chunk from the expected
manual section among the 4 retrieved, and how high (recall@4, MRR). It needs no key and gives the same score
on every run, so it can block a merge; the floor is in eval/thresholds.json. The job answer-eval scores the
answers themselves with DeepEval (Correctness by GEval, Faithfulness), Gemini judging Groq's answers, on
8 questions per pull request. It is advisory: never required, continue-on-error, skipped for Dependabot.

## Consequences
A pull request that loses the right sections cannot be merged. A pull request that keeps retrieval but makes
the prompt worse is not blocked; its effect is visible in answer-eval's summary and must be read by the
reviewer. Raising the floor after an improvement is a deliberate change to eval/thresholds.json in the same
pull request.
