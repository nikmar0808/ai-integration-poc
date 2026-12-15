"""The mock work-order API refuses wrong tokens and enforces scopes (no network, no Keycloak)."""
import asyncio

import httpx2
from cryptography.hazmat.primitives.asymmetric import rsa

from poc.workorders.api import create_app
from tests.tokens import token, verifier

NEW = {"asset_id": "P-104", "failure_code": "SEAL_LEAK", "priority": 2, "summary": "Seal dripping at pump P-104."}


def call(method, path, tok=None, **kw):
    """One request against a fresh API instance, in-process."""
    async def go():
        app = create_app(verifier=verifier("workorder-api"))
        headers = {"Authorization": f"Bearer {tok}"} if tok else {}
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://api") as c:
            return await c.request(method, path, headers=headers, **kw)
    return asyncio.run(go())


def test_no_token_is_401():
    assert call("GET", "/assets/P-104").status_code == 401


def test_token_for_the_mcp_server_is_refused_by_the_api():
    # an agent's token (aud workorder-mcp) replayed against the API: refused, not passed through
    r = call("GET", "/assets/P-104", token("agent-maintainer"))
    assert r.status_code == 401 and "Audience" in r.json()["detail"]


def test_expired_token_is_401():
    assert call("GET", "/assets/P-104", token("workorder-mcp", lifetime=-120)).status_code == 401


def test_token_signed_by_another_key_is_401():
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert call("GET", "/assets/P-104", token("workorder-mcp", key=other)).status_code == 401


def test_mcp_server_identity_can_create_but_not_approve():
    r = call("POST", "/workorders", token("workorder-mcp"), json=NEW)
    assert r.status_code == 201 and r.json()["status"] == "WAPPR"
    r = call("POST", "/workorders/WO-1003/approve", token("workorder-mcp"))
    assert r.status_code == 403


def test_supervisor_approves_wappr_only():
    assert call("POST", "/workorders/WO-1003/approve", token("supervisor-console")).json()["status"] == "APPR"
    assert call("POST", "/workorders/WO-1004/approve", token("supervisor-console")).status_code == 409
