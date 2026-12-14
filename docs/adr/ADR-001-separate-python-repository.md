# ADR-001: A separate, Python-first repository for POC 7

Date: 14 December 2026. Status: accepted.

## Context
POC 7 adds AI to the learner's integration work. The earlier backend (eai-backend-poc and its copies) is Java and
Python with Kafka and Kubernetes. Paid AI work, in the learner's research of 24 November 2026, is overwhelmingly
Python (42% of 81 filtered postings) and rarely Java (2%).

## Decision
A new public repository, ai-integration-poc, in Python, with the same branch flow and rules as POC 5 and POC 6:
feature branches squash-merged into develop through pull requests with required checks; develop promoted to main.

## Consequences
The AI work reads on its own as a portfolio piece. Nothing is shared in code with the earlier backend; Keycloak and
PostgreSQL are reused as services in later stages. The repository's settings are copied from eai-aws-poc and its
required checks are set by scripts/set-required-checks.ps1.
