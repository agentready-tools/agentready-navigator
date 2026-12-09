"""Opt-in account key issuance for an already authenticated host integration."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import re

import httpx

from ._version import USER_AGENT

_ISSUE_URL = "https://agentready-tools.com/api/waitlist"
_SESSION_FORMAT = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", re.ASCII)
_ACCOUNT_SECRET = re.compile(r"ar_[A-Za-z0-9_-]{32}", re.ASCII)
_TOKEN_ID = re.compile(r"tok_[0-9a-f]{16}", re.ASCII)
_UNKNOWN = "Account token issuance could not be confirmed. Check your account token list before trying again."
_REJECTED = {
    400: "AgentReady rejected the token request.",
    401: "AgentReady did not accept the session. Sign in through the hosted account flow.",
    403: "AgentReady did not authorize this request.",
    409: "AgentReady reports a token conflict or limit. Check your account token list.",
    429: "AgentReady rate-limited the request. No retry was sent.",
}


class AccountTokenError(RuntimeError):
    """A safe error without HTTP requests, response bodies, or credentials."""

    def __init__(self, message: str, *, status_code: int | None = None,
                 outcome_unknown: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.outcome_unknown = outcome_unknown


@dataclass(frozen=True, slots=True)
class IssuedAccountToken:
    """The secret is returned only at issuance; save it to a protected store.

    Repr/str omit the secret. Never serialize, log or pass this object (or
    .secret) to a model or telemetry. This is not a secret storage object.
    """

    secret: str = field(repr=False, compare=False)
    token_id: str
    name: str


def _parse_result(raw: bytes, *, name: str) -> IssuedAccountToken | None:
    try:
        result = json.loads(raw)
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(result, dict) or result.get("ok") is not True:
        return None
    secret = result.get("secret")
    token = result.get("token")
    if not isinstance(secret, str) or not _ACCOUNT_SECRET.fullmatch(secret) or not isinstance(token, dict):
        return None
    token_id = token.get("token_id")
    if not isinstance(token_id, str) or not _TOKEN_ID.fullmatch(token_id) or token.get("name") != name:
        return None
    return IssuedAccountToken(secret, token_id, name)


async def _issue(client: httpx.AsyncClient, *, name: str, clerk_session: str) -> IssuedAccountToken:
    async with client.stream(
        "POST", _ISSUE_URL,
        json={"type": "account_tokens", "action": "issue", "name": name},
        headers={"Authorization": "Bearer " + clerk_session, "Accept": "application/json"},
    ) as response:
        status = response.status_code
        if status in _REJECTED:
            raise AccountTokenError(_REJECTED[status], status_code=status)
        mime = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if status != 200 or mime != "application/json":
            raise AccountTokenError(_UNKNOWN, status_code=status, outcome_unknown=True)
        raw = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=4096):
            raw.extend(chunk)
            if len(raw) > 16_384:
                raise AccountTokenError(_UNKNOWN, status_code=status, outcome_unknown=True)
        result = _parse_result(bytes(raw), name=name)
        if result is None:
            raise AccountTokenError(_UNKNOWN, status_code=status, outcome_unknown=True)
        return result


async def issue_account_token(
    *, name: str, clerk_session: str, transport: httpx.AsyncBaseTransport | None = None,
) -> IssuedAccountToken:
    """Issue once after the signed-in account owner explicitly requests a key.

    The authorized host integration must already hold a short-lived Clerk
    session for AgentReady. This function neither signs the user in nor
    accepts passwords, cookies, or AgentReady API keys as session proof.
    It does not follow redirects or retry the mutation. On ambiguous
    results, check the hosted account token list before another issuance.
    Keep the session and the issued secret out of prompts, logs and URLs.
    """
    if not isinstance(clerk_session, str) or len(clerk_session) > 8192 or not _SESSION_FORMAT.fullmatch(clerk_session):
        raise ValueError("Provide a short-lived AgentReady Clerk session from the signed-in host.")
    if not isinstance(name, str):
        raise ValueError("Token name must be 1 to 60 characters of plain text.")
    name = name.strip()
    if (not name or sum(1 if ord(c) <= 0xffff else 2 for c in name) > 60
            or any(not c.isprintable() for c in name)
            or _ACCOUNT_SECRET.search(name) or _SESSION_FORMAT.search(name)):
        raise ValueError("Token name must be 1 to 60 characters of plain text, without credentials.")
    async with httpx.AsyncClient(
        follow_redirects=False,
        trust_env=False,
        timeout=httpx.Timeout(5),
        transport=transport,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        try:
            return await asyncio.wait_for(_issue(client, name=name, clerk_session=clerk_session), timeout=8)
        except (httpx.RequestError, TimeoutError, asyncio.TimeoutError):
            pass
    raise AccountTokenError(_UNKNOWN, outcome_unknown=True)
