"""How the MCP server calls the work-order API: with ITS OWN token, never the agent's.

No token passthrough: the agent's token was issued for audience workorder-mcp and the API would refuse
it anyway. The server gets its own token (client credentials grant, client workorder-mcp, audience
workorder-api, scopes read+write but NOT approve) and says which agent it acts for in X-On-Behalf-Of.
J2EE comparison (hands-on): a WebLogic run-as identity calling a back end, with the original user
passed along for the audit record.
"""
import os
import time
from typing import Awaitable, Callable

import httpx2

API_URL = os.environ.get("WORKORDER_API_URL", "http://127.0.0.1:8200")
TOKEN_URL = os.environ.get("OIDC_TOKEN_URL",
                           "http://127.0.0.1:8181/realms/northvale/protocol/openid-connect/token")

TokenProvider = Callable[[], Awaitable[str]]


class ClientCredentials:
    """Fetches a token for this server from Keycloak and reuses it until 30 s before it expires."""

    def __init__(self, client_id: str = "workorder-mcp", secret: str | None = None, token_url: str = TOKEN_URL):
        self.client_id, self.token_url = client_id, token_url
        self.secret = secret if secret is not None else os.environ.get("MCP_CLIENT_SECRET", "")
        self._token, self._expires = "", 0.0

    async def __call__(self) -> str:
        if time.time() < self._expires - 30:
            return self._token
        async with httpx2.AsyncClient(timeout=10) as http:
            r = await http.post(self.token_url, data={"grant_type": "client_credentials",
                                                      "client_id": self.client_id, "client_secret": self.secret})
        r.raise_for_status()
        body = r.json()
        self._token, self._expires = body["access_token"], time.time() + body["expires_in"]
        return self._token


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(f"work-order API said {status}: {detail}")
        self.status, self.detail = status, detail


class ApiClient:
    def __init__(self, token_provider: TokenProvider, base_url: str = API_URL,
                 transport: httpx2.AsyncBaseTransport | None = None):
        # transport: tests pass an ASGITransport so the API runs in-process, no network
        self._token = token_provider
        self._http = httpx2.AsyncClient(base_url=base_url, transport=transport, timeout=10)

    async def _call(self, method: str, path: str, on_behalf_of: str, **kw):
        headers = {"Authorization": f"Bearer {await self._token()}", "X-On-Behalf-Of": on_behalf_of}
        r = await self._http.request(method, path, headers=headers, **kw)
        if r.status_code >= 400:
            raise ApiError(r.status_code, r.json().get("detail", r.text) if r.content else "")
        return r.json()

    async def get_asset(self, asset_id: str, on_behalf_of: str):
        return await self._call("GET", f"/assets/{asset_id}", on_behalf_of)

    async def list_work_orders(self, asset_id: str, status: str | None, on_behalf_of: str):
        params = {"asset_id": asset_id} | ({"status": status} if status else {})
        return await self._call("GET", "/workorders", on_behalf_of, params=params)

    async def create_work_order(self, body: dict, on_behalf_of: str):
        return await self._call("POST", "/workorders", on_behalf_of, json=body)
