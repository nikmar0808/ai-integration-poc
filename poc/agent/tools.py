"""The agent's tools: the Stage 3 MCP server's three tools, plus a search of the manuals (Stage 2).

The model only ever sees the tools on ALLOWED, whatever the MCP server offers; a new tool on the server does
not reach the agent until someone adds it here. Every call returns plain JSON-like data.
"""
import json
import os

import httpx2

from mcp import Client
from mcp.client.streamable_http import streamable_http_client

ALLOWED = ("get_asset", "list_work_orders", "request_work_order", "search_manuals")
WRITE_TOOLS = {"request_work_order"}       # calls that change the work-order system: held for a person
MCP_URL = os.environ.get("MCP_SERVER_URL", "http://127.0.0.1:8300/mcp")

SEARCH_MANUALS = {
    "name": "search_manuals",
    "description": "Search Northvale Water's equipment manuals. Returns the 4 most relevant sections, each with "
                   "an id to cite, e.g. pump-p100#bearing-overheating-1.",
    "inputSchema": {"type": "object", "properties": {"query": {"type": "string", "description": "What to look for"}},
                    "required": ["query"], "additionalProperties": False},
}


class BearerAuth(httpx2.Auth):
    """Adds a fresh token to every request, so a long run outlives the 5-minute token lifetime."""

    def __init__(self, token_provider):
        self.token_provider = token_provider

    async def async_auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {await self.token_provider()}"
        yield request


class AgentTools:
    """Opened with `async with`; holds one MCP session for the whole agent run."""

    def __init__(self, token_provider, retriever, url: str = MCP_URL):
        # retriever(query) -> list of {"id", "text"}; token_provider: async () -> agent-maintainer's token
        self.token_provider, self.retriever, self.url = token_provider, retriever, url

    async def __aenter__(self):
        self._http = httpx2.AsyncClient(auth=BearerAuth(self.token_provider), timeout=30)
        await self._http.__aenter__()
        self._client = Client(streamable_http_client(self.url, http_client=self._http))
        self.session = await self._client.__aenter__()
        return self

    async def __aexit__(self, *exc):
        await self._client.__aexit__(*exc)
        await self._http.__aexit__(*exc)

    async def specs(self) -> list[dict]:
        """Tool descriptions in the chat-completions format, for the allowed tools only."""
        listed = (await self.session.list_tools()).tools
        found = [{"name": t.name, "description": t.description or "", "inputSchema": t.input_schema}
                 for t in listed if t.name in ALLOWED] + [SEARCH_MANUALS]
        return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                  "parameters": t["inputSchema"]}} for t in found]

    async def call(self, name: str, args: dict):
        if name == "search_manuals":
            return {"sections": self.retriever(str(args.get("query", "")))}
        r = await self.session.call_tool(name, args)
        if r.is_error:
            return {"error": " ".join(getattr(c, "text", "") for c in r.content)[:500]}
        if r.structured_content is not None:
            return r.structured_content.get("result", r.structured_content)
        return json.loads(r.content[0].text)


def citable_ids(value) -> set[str]:
    """Ids a final answer may cite: work-order numbers, asset ids and manual section ids seen in a result."""
    found = set()
    if isinstance(value, dict):
        for k, v in value.items():
            if k in ("wonum", "asset_id", "id") and isinstance(v, str):
                found.add(v)
            found |= citable_ids(v)
    elif isinstance(value, list):
        for v in value:
            found |= citable_ids(v)
    return found


def manual_retriever():
    """search_manuals backed by Stage 2's pgvector store (PostgreSQL must be running and ingested)."""
    from ..rag.answer import retrieve
    from ..rag.store import connect
    conn = connect()

    def search(query: str) -> list[dict]:
        return [{"id": h.id, "text": h.text} for h in retrieve(conn, query)]
    return search
