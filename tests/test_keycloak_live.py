"""The same rules with REAL Keycloak tokens (marker: keycloak). Needs the northvale realm on 127.0.0.1:8181
and the clients' secret in POC7_CLIENT_SECRET. Run on the laptop:  python -m pytest -q -m keycloak
"""
import asyncio
import os

import httpx2
import pytest

from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from poc.auth import JwtVerifier
from poc.mcp_server.apiclient import ClientCredentials
from poc.mcp_server.audit import AuditLog
from poc.workorders.api import create_app
from tests.servers import running_mcp

pytestmark = pytest.mark.keycloak
SECRET = os.environ.get("POC7_CLIENT_SECRET", "")


def kc_token(client: str) -> str:
    return asyncio.run(ClientCredentials(client, SECRET)())


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    if not SECRET:
        pytest.fail("POC7_CLIENT_SECRET is not set")
    api_app = create_app()                                   # real JwtVerifier: JWKS from Keycloak
    audit = AuditLog(str(tmp_path_factory.mktemp("logs") / "audit.jsonl"))
    with running_mcp(api_app, JwtVerifier(audience="workorder-mcp"),
                     ClientCredentials("workorder-mcp", SECRET), audit) as url:
        yield url, api_app, audit


def call(url, client, tool, args):
    tok = kc_token(client)          # fetched first: kc_token runs its own event loop

    async def go():
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {tok}"}, timeout=30) as h:
            async with Client(streamable_http_client(url, http_client=h)) as c:
                return await c.call_tool(tool, args)
    return asyncio.run(go())


def test_outsider_is_refused(live):
    r = httpx2.post(live[0], json={}, headers={"Authorization": f"Bearer {kc_token('outsider')}"}, timeout=10)
    assert r.status_code == 403


def test_readonly_reads_but_cannot_request(live):
    assert not call(live[0], "agent-readonly", "get_asset", {"asset_id": "P-104"}).is_error
    args = {"asset_id": "P-104", "failure_code": "SEAL_LEAK", "priority": 2, "summary": "Seal dripping at P-104."}
    assert call(live[0], "agent-readonly", "request_work_order", args).is_error


def test_maintainer_request_is_wappr_and_only_the_supervisor_approves(live):
    args = {"asset_id": "B-05", "failure_code": "OVERHEAT", "priority": 2, "summary": "Blower B-05 running hot."}
    wo = call(live[0], "agent-maintainer", "request_work_order", args).structured_content["work_order"]
    assert wo["status"] == "WAPPR" and wo["on_behalf_of"] == "agent-maintainer"

    async def post(tok):
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=live[1]), base_url="http://api") as c:
            return await c.post(f"/workorders/{wo['wonum']}/approve", headers={"Authorization": f"Bearer {tok}"})

    def approve(client):
        return asyncio.run(post(kc_token(client)))
    assert approve("agent-maintainer").status_code == 401    # wrong audience
    assert approve("workorder-mcp").status_code == 403       # no approve scope
    assert approve("supervisor-console").json()["status"] == "APPR"
