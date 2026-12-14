"""Signed access tokens (JWT, HS256).

Claims: ``sub`` (employee id), ``role``, ``ver`` (account token version), ``iat``, ``exp``,
``iss``, ``aud`` and ``jti``. Every request re-reads the account, so a deactivated account, a
changed role or a logout (``ver`` bump) takes effect immediately, not when the token expires.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

ALGORITHM = "HS256"
ISSUER = "enterprisemind"
AUDIENCE = "enterprisemind-api"
MIN_SECRET_LENGTH = 32


class TokenError(Exception):
    """Missing, malformed, expired or tampered token."""


@dataclass(frozen=True)
class TokenClaims:
    employee_id: str
    role: str
    version: int
    token_id: str
    expires_at: datetime


class TokenService:
    def __init__(self, secret: str, ttl_minutes: int = 30) -> None:
        if not secret or len(secret) < MIN_SECRET_LENGTH:
            raise ValueError(f"EM_JWT_SECRET must be at least {MIN_SECRET_LENGTH} characters")
        self._secret = secret
        self.ttl = timedelta(minutes=ttl_minutes)

    def issue(self, employee_id: str, role: str, version: int,
              now: datetime | None = None) -> tuple[str, datetime]:  # fmt: skip
        now = now or datetime.now(UTC)
        exp = now + self.ttl
        claims = {
            "sub": employee_id, "role": role, "ver": version, "iat": now, "exp": exp,
            "iss": ISSUER, "aud": AUDIENCE, "jti": secrets.token_hex(8),
        }  # fmt: skip
        return jwt.encode(claims, self._secret, algorithm=ALGORITHM), exp

    def verify(self, token: str) -> TokenClaims:
        try:
            c = jwt.decode(
                token, self._secret, algorithms=[ALGORITHM], audience=AUDIENCE, issuer=ISSUER,
                options={"require": ["sub", "role", "ver", "iat", "exp", "jti"]},
            )  # fmt: skip
        except jwt.PyJWTError as exc:
            raise TokenError(type(exc).__name__) from exc
        return TokenClaims(c["sub"], c["role"], int(c["ver"]), c["jti"],
                           datetime.fromtimestamp(c["exp"], UTC))  # fmt: skip
