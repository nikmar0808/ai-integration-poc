"""Checking OAuth2 access tokens (JWTs) issued by Keycloak, for both the work-order API and the MCP server.

A token is accepted only if all of these hold:
  signature  made by the realm's private key (public keys fetched from the realm's JWKS address)
  iss        the realm that issues tokens (OIDC_ISSUER)
  aud        THIS service (workorder-api or workorder-mcp): a token issued for another service is refused,
             which is what stops one service from replaying a token it received against another
  exp        not expired (PyJWT checks it; 30 s of clock skew allowed)
Scopes ("scope" claim, space-separated) decide what the caller may do; azp names the calling client.
"""
import os
from dataclasses import dataclass

import jwt  # PyJWT

ISSUER = os.environ.get("OIDC_ISSUER", "http://localhost:8181/realms/northvale")
# Fetched from 127.0.0.1 although the issuer says localhost: the same split as POC 2 (KC_HOSTNAME).
JWKS_URL = os.environ.get("OIDC_JWKS_URL", "http://127.0.0.1:8181/realms/northvale/protocol/openid-connect/certs")


@dataclass(frozen=True)
class Caller:
    client_id: str          # azp: which client (agent, server, console) is calling
    subject: str | None     # sub: the service account behind it
    scopes: frozenset[str]
    expires_at: int


class TokenRejected(Exception):
    """The token is missing, malformed, expired, not for this service, or not signed by the realm."""


class JwtVerifier:
    def __init__(self, audience: str, issuer: str = ISSUER, jwks_url: str = JWKS_URL, key=None):
        # key: tests pass a public key directly; normally the realm's keys are fetched and cached.
        self.audience, self.issuer, self._key = audience, issuer, key
        self._jwks = None if key is not None else jwt.PyJWKClient(jwks_url, cache_keys=True)

    def verify(self, token: str) -> Caller:
        try:
            key = self._key or self._jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=["RS256"], audience=self.audience,
                                issuer=self.issuer, leeway=30,
                                options={"require": ["exp", "iat", "iss", "aud", "azp"]})
        except jwt.PyJWTError as err:
            raise TokenRejected(f"{type(err).__name__}: {err}") from err
        return Caller(client_id=claims["azp"], subject=claims.get("sub"),
                      scopes=frozenset((claims.get("scope") or "").split()), expires_at=claims["exp"])
