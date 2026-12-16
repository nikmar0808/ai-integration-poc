"""python -m poc.agent "Why does pump P-104 keep tripping?"

Needs, all on the laptop: Keycloak (poc7-keycloak), PostgreSQL with the manuals ingested (poc7-pgvector),
the work-order API (python -m poc.workorders) and the MCP server (python -m poc.mcp_server); Phoenix
(poc7-phoenix) for the trace. The agent connects to the MCP server as agent-maintainer.
"""
import asyncio
import json
import os
import sys

import openai

from ..config import load_dotenv, providers_in_order
from ..quiet import quiet_connection_lost
from ..mcp_server.apiclient import ClientCredentials
from .guard import PromptGuard
from .loop import run_agent
from .tools import AgentTools, manual_retriever
from .tracing import make_tracer_provider


def ask_person(name: str, args: dict) -> bool:
    """The human in the loop: show exactly what would be created, and create it only on 'y'."""
    print(f"\n  The agent wants to call {name}:")
    for k, v in args.items():
        print(f"    {k}: {v}")
    try:
        return input("  Create this work order? [y/N] ").strip().lower() == "y"
    except EOFError:            # no console input left (a script piped one answer): treat as no
        print()
        return False


async def main_async(question: str) -> int:
    providers = providers_in_order()
    guard_client = None
    if os.environ.get("GROQ_API_KEY"):
        guard_client = openai.OpenAI(base_url=os.environ["GROQ_BASE_URL"], api_key=os.environ["GROQ_API_KEY"],
                                     timeout=15, max_retries=4)  # 429s are common here: back off and retry
    tracer_provider = make_tracer_provider()
    tracer = tracer_provider.get_tracer("poc.agent")
    token = ClientCredentials("agent-maintainer", secret=os.environ.get("POC7_CLIENT_SECRET", ""))
    try:
        async with AgentTools(token, manual_retriever()) as tools:
            res = await run_agent(question, tools, providers, tracer, confirm=ask_person,
                                  guard=PromptGuard(guard_client))
    finally:
        tracer_provider.shutdown()               # sends the last spans to Phoenix before exiting
    print("\n" + (res.answer or "(no answer)"))
    print(f"\n  stop: {res.stop_reason} | steps: {res.steps} | tokens: {res.tokens} | "
          f"notional USD {res.usd_notional:.5f}")
    print(f"  cited: {', '.join(res.citations) or '-'}")
    print(f"  work orders created: {json.dumps([w.get('work_order', w) for w in res.writes])}")
    print(f"  writes refused: {len(res.refused_writes)}")
    print(f"  trace: {res.trace_id} (Phoenix http://127.0.0.1:6006, project poc7-agent)")
    return 0 if res.stop_reason == "answered" else 1


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # model text on a Windows console
    question = " ".join(sys.argv[1:])
    if not question:
        print('usage: python -m poc.agent "question"', file=sys.stderr)
        return 2
    load_dotenv()
    quiet_connection_lost()          # Windows: no traceback when a connection closes (poc/quiet.py)
    return asyncio.run(main_async(question))


if __name__ == "__main__":
    raise SystemExit(main())
