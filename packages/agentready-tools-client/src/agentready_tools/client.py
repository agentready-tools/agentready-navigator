"""Read-only catalog discovery; no vendor calls or automatic token storage."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import datetime, timezone, date
from email.utils import parsedate_to_datetime
import json
import math
import re
from typing import TYPE_CHECKING, Literal
from urllib.parse import urlsplit

import httpx

from ._version import USER_AGENT

if TYPE_CHECKING:
    from langchain_core.tools import BaseTool
    from ._exa import ExaSearch

from .account import IssuedAccountToken, issue_account_token as _issue_account_token

_ORIGIN = "https://agentready-tools.com"
_SLUG = re.compile(r"[a-z0-9-]{1,128}", re.ASCII)
_TOKEN = re.compile(r"ar_[a-zA-Z0-9_-]{16,256}", re.ASCII)
_KEY_REQUIRED = {"free_key", "key_required", "paid_key"}
_LIMIT = 10

AccessStatus = Literal["not_checked", "unknown", "verified_keyless", "key_required"]


class AgentReadyError(RuntimeError):
    """Request or response failure, without echoed credentials or query text."""

    def __init__(self, message: str, *, status_code: int | None = None,
                 retry_after: float | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


@dataclass(frozen=True)
class AccessEvidence:
    """Historical AgentReady observation for one request, not an entire provider."""

    access: str
    verified_at: date
    example_request: str | None
    source_url: str | None
    status_code: int | None
    observed: tuple[str, ...]
    api_base: str | None = None
    evidence_scope: Literal["recorded_example_request"] = "recorded_example_request"


@dataclass(frozen=True)
class Candidate:
    """A catalog lead in rank order, not a confirmed match for the user's task."""

    slug: str
    name: str
    listing_url: str
    url: str | None
    description: str
    access: AccessEvidence | None = None
    access_status: AccessStatus = "not_checked"
    access_reason: str | None = None


@dataclass(frozen=True)
class CandidateReport:
    """Evidence buckets are relative to the no-API-key criterion.

    If no_api_key=True, matches contains only verified. Otherwise it contains
    all inspected catalog leads, in rank order. Unknown is not a verified pass.
    """

    matches: tuple[Candidate, ...]
    verified: tuple[Candidate, ...]
    unknown: tuple[Candidate, ...]
    excluded: tuple[Candidate, ...]


def _https(value: object) -> str | None:
    if not isinstance(value, str) or not value or any(ord(c) < 33 for c in value):
        return None
    try:
        p = urlsplit(value)
        if p.scheme == "https" and p.hostname and p.username is None and p.password is None:
            return value
    except ValueError:
        pass
    return None


def _text(value: object, limit: int) -> str:
    return value[:limit] if isinstance(value, str) else ""


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    if raw.isascii() and raw.isdigit() and len(raw) <= 9:
        return float(raw)
    try:
        when = parsedate_to_datetime(raw)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return max(0., (when - datetime.now(timezone.utc)).total_seconds())
    except (OverflowError, TypeError, ValueError):
        return None


def _example(value: object) -> str | None:
    # The catalog stores GET URLs bare and some POST examples as descriptive
    # text. This verifies document shape; it never executes a vendor request.
    text = _text(value, 1500)
    parts = text.split(maxsplit=2)
    url = parts[1] if len(parts) >= 2 and parts[0] in {"GET", "POST"} else text
    return text if _https(url) else None


def _parse_access(value: object) -> AccessEvidence | None:
    if not isinstance(value, dict):
        return None
    access = value.get("access")
    if type(access) is not str:
        return None
    stamp = value.get("verified_at")
    if not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", stamp):
        return None
    try:
        checked = date.fromisoformat(stamp)
    except ValueError:
        return None
    raw = value.get("evidence")
    status = raw.get("status") if isinstance(raw, dict) else None
    observed = raw.get("observed") if isinstance(raw, dict) else None
    return AccessEvidence(
        access, checked, _example(value.get("example_request")),
        _https(value.get("source_url")),
        status if type(status) is int else None,
        tuple(_text(item, 200) for item in observed[:20] if isinstance(item, str) and item.strip())
        if isinstance(observed, list) else (),
        api_base=_https(value.get("api_base")),
    )


class AgentReady:
    """Async client for AgentReady's public search and evidence endpoints.

    Supply an account token explicitly, never in query text; the client does
    not read credential variables or retain temporary tokens. Queries should
    contain public search terms only. Use as an async context manager or call
    aclose explicitly.
    """

    def __init__(self, *, token: str | None = None,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        if token is not None and (not isinstance(token, str) or not _TOKEN.fullmatch(token)):
            raise ValueError("token must be an AgentReady account token")
        self._token = token
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(5.0),
            transport=transport,
            follow_redirects=False,
            trust_env=False,
            headers={"Accept": "application/json, application/ld+json", "User-Agent": USER_AGENT},
        )

    @staticmethod
    async def issue_account_token(
        *, name: str, clerk_session: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> IssuedAccountToken:
        """Issue a key once from an explicitly authenticated owner session."""
        return await _issue_account_token(
            name=name, clerk_session=clerk_session, transport=transport,
        )

    @staticmethod
    def exa(
        *, api_key: str, transport: httpx.AsyncBaseTransport | None = None,
    ) -> ExaSearch:
        """Use an explicitly provided Exa key directly, never via AgentReady.

        The caller selects the vendor and operation. This client does not
        infer credentials or automatically execute a catalog recommendation.
        """
        from ._exa import ExaSearch

        return ExaSearch(api_key=api_key, transport=transport)

    def as_langchain_tool(self) -> BaseTool:
        """Expose read-only lookup through the optional LangChain adapter.

        Keep this client open while the tool is in use. Account operations
        and tokens are not exposed as inputs or outputs of the tool.
        """
        from ._langchain import make_tool

        return make_tool(self)

    async def __aenter__(self) -> AgentReady:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _once(self, path: str, params: dict[str, str | int] | None) -> object:
        headers = {"X-AgentReady-Token": self._token} if path == "/api/search" and self._token else {}
        url = _ORIGIN + path
        async with self._client.stream("GET", url, params=params, headers=headers) as response:
            status = response.status_code
            if status == 429:
                raise AgentReadyError("AgentReady rate limit reached", status_code=status,
                                      retry_after=_retry_after(response))
            if not 200 <= status < 300:
                raise AgentReadyError(f"AgentReady returned HTTP {status}", status_code=status)
            mime = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if not (mime == "application/json" or mime.endswith("+json")):
                raise AgentReadyError("AgentReady returned a non-JSON response")
            body = bytearray()
            async for data in response.aiter_bytes(chunk_size=65536):
                body.extend(data)
                if len(body) > 512_000:
                    raise AgentReadyError("AgentReady response exceeded size limit")
            try:
                return json.loads(body)
            except (UnicodeDecodeError, ValueError, RecursionError):
                raise AgentReadyError("AgentReady returned invalid JSON") from None

    async def _get(self, path: str, params: dict[str, str | int] | None = None) -> object:
        if self._client.is_closed:
            raise AgentReadyError("AgentReady client is closed")
        for attempt in range(2):
            try:
                return await asyncio.wait_for(self._once(path, params), timeout=8)
            except AgentReadyError as exc:
                # Honor the server delay, or surface it rather than retry prematurely.
                if attempt or exc.status_code != 429 or exc.retry_after is None or exc.retry_after > 2:
                    raise
                await asyncio.sleep(exc.retry_after)
            except (httpx.RequestError, TimeoutError, asyncio.TimeoutError):
                raise AgentReadyError("AgentReady request could not be completed") from None
        raise AssertionError("retry loop exhausted")

    async def search(self, query: str, *, limit: int = 3) -> list[Candidate]:
        if not isinstance(query, str) or not query.strip() or len(query.strip()) > 512:
            raise ValueError("query must contain 1 to 512 characters")
        if type(limit) is not int or not 1 <= limit <= _LIMIT:
            raise ValueError(f"limit must be an integer from 1 to {_LIMIT}")
        data = await self._get("/api/search", {"q": query.strip(), "limit": limit})
        if not isinstance(data, dict) or not isinstance(data.get("tools"), list):
            raise AgentReadyError("AgentReady search response has no list of tools")
        result: list[Candidate] = []
        seen: set[str] = set()
        for item in data["tools"][:limit]:
            if not isinstance(item, dict):
                continue
            slug = item.get("slug")
            if not isinstance(slug, str) or not _SLUG.fullmatch(slug) or slug in seen:
                continue
            if not isinstance(item.get("name"), str) or not item["name"].strip():
                continue
            seen.add(slug)
            result.append(Candidate(slug, item["name"][:160], f"{_ORIGIN}/tools/{slug}",
                                    _https(item.get("url")), _text(item.get("description"), 1000)))
        if data["tools"] and not result:
            raise AgentReadyError("AgentReady search response contained no valid tool records")
        return result

    async def find_candidates(self, query: str, *, no_api_key: bool = True,
                              limit: int = 3, timeout: float = 20.0) -> CandidateReport:
        """Search and inspect evidence under one overall time budget.

        If the initial search does not finish there is no result to return.
        If the budget runs out during evidence checks, unverified leads are
        returned as unknown with the reason `deadline_exceeded`.
        """
        if type(no_api_key) is not bool:
            raise ValueError("no_api_key must be a boolean")
        if type(timeout) not in (int, float) or not 0 < timeout <= 60 or not math.isfinite(timeout):
            raise ValueError("timeout must be finite, positive, and at most 60 seconds")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        try:
            hits = await asyncio.wait_for(self.search(query, limit=limit), timeout=timeout)
        except asyncio.TimeoutError:
            raise AgentReadyError("AgentReady candidate search exceeded its time limit") from None
        checked: list[Candidate] = []
        rate_limited = False
        expired = False
        for hit in hits:
            access = None
            remaining = deadline - loop.time()
            expired = expired or remaining <= 0
            reason = ("rate_limited" if rate_limited else
                      "deadline_exceeded" if expired else "no_valid_access_evidence")
            if not rate_limited and not expired:
                try:
                    detail = await asyncio.wait_for(
                        self._get(f"/tools/{hit.slug}.json"), timeout=remaining,
                    )
                    if isinstance(detail, dict) and detail.get("slug") == hit.slug:
                        access = _parse_access(detail.get("verified_access"))
                    else:
                        reason = "invalid_detail_record"
                except asyncio.TimeoutError:
                    expired = True
                    reason = "deadline_exceeded"
                except AgentReadyError as exc:
                    rate_limited = exc.status_code == 429
                    reason = "rate_limited" if rate_limited else "detail_unavailable"
            status: AccessStatus = "unknown"
            if access is not None:
                if (access.access == "keyless" and access.example_request and access.observed
                        and access.status_code is not None and 200 <= access.status_code < 300):
                    status = "verified_keyless"
                    reason = "recorded_example_request"
                elif access.access in _KEY_REQUIRED and (access.source_url or access.example_request):
                    status = "key_required"
                    reason = "catalog_records_key_required"
            checked.append(replace(hit, access=access, access_status=status, access_reason=reason))
        verified = tuple(c for c in checked if c.access_status == "verified_keyless")
        unknown = tuple(c for c in checked if c.access_status == "unknown")
        excluded = tuple(c for c in checked if c.access_status == "key_required")
        return CandidateReport(verified if no_api_key else tuple(checked), verified, unknown, excluded)
