"""Test-only token factory: a throw-away RSA key pair stands in for Keycloak's realm key.

Tokens carry the same claims Keycloak issues (seen in pre-check round 0): iss, aud, azp, sub, scope,
iat, exp. Services under test get the public key instead of fetching the realm's JWKS.
"""
import time
import uuid

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from poc.auth import ISSUER, JwtVerifier

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_KEY = _KEY.public_key()

# Same clients, audiences and scopes as keycloak/northvale-realm.json
CLIENTS = {
    "agent-readonly": ("workorder-mcp", "workorders.read"),
    "agent-maintainer": ("workorder-mcp", "workorders.read workorders.write"),
    "outsider": ("workorder-mcp", ""),
    "workorder-mcp": ("workorder-api", "workorders.read workorders.write"),
    "supervisor-console": ("workorder-api", "workorders.read workorders.approve"),
}


def token(client: str, lifetime: int = 300, key=_KEY, **override) -> str:
    aud, scope = CLIENTS[client]
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": aud, "azp": client, "sub": str(uuid.uuid4()), "scope": scope,
              "iat": now, "exp": now + lifetime} | override
    return jwt.encode(claims, key, algorithm="RS256")


def verifier(audience: str) -> JwtVerifier:
    return JwtVerifier(audience=audience, key=PUBLIC_KEY)
