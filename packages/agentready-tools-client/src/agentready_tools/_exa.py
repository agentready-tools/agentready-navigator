"""Explicit, metered, bring-your-own-key access to Exa Search only."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from http.cookiejar import CookieJar, DefaultCookiePolicy
import json
import re
from urllib.parse import urlsplit

import httpx

from ._version import USER_AGENT

_SEARCH_URL = "https://api.exa.ai/search"
_MAX_BODY = 128 * 1024
_MAX_QUERY = 512
_MAX_RESULTS = 10
_DEADLINE = 12
_AGENTREADY_SECRET = re.compile(r"(?<![A-Za-z0-9_])(?:art_|ar_)[A-Za-z0-9_-]{32}(?![A-Za-z0-9_-])")
_STATUS = {
    400: "Exa rejected the search request.",
    401: "Exa did not accept the API key.",
    402: "Exa declined the request for billing reasons.",
    403: "Exa did not authorize the request.",
    429: "Exa rate-limited the search.",
}


class ExaSearchError(RuntimeError):
    """An Exa request failed; input, credentials and vendor output are omitted."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class ExaResult:
    """A link surfaced by Exa, not content fetched or verified by this client."""

    title: str
    url: str


class _NoCookies(DefaultCookiePolicy):
    def set_ok(self, cookie, request):
        return False


def _link(raw: object) -> str | None:
    if not isinstance(raw, str) or not raw or len(raw) > 2048 or any(
        ch.isspace() or not ch.isprintable() or ch == "\\" for ch in raw
    ):
        return None
    try:
        parts = urlsplit(raw)
        if (parts.scheme in {"http", "https"} and parts.hostname
                and parts.username is None and parts.password is None):
            return raw
    except ValueError:
        pass
    return None


class ExaSearch:
    """Direct Exa Search with an explicit Exa key; requests may incur charges.

    Query text is sent to Exa, not to AgentReady. Keep confidential content
    and credentials out of searches. This client neither follows result links
    nor retries a vendor operation. Call aclose or use an async context.
    """

    def __init__(self, *, api_key: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        if (not isinstance(api_key, str) or not 8 <= len(api_key) <= 512
                or not api_key.isascii() or not api_key.isprintable()
                or any(ch.isspace() for ch in api_key)
                or api_key.lower().startswith(("ar_", "art_", "tok_", "tt_"))):
            raise ValueError("Provide an explicit Exa API key, not an AgentReady key.")
        self._api_key = api_key
        self._client = httpx.AsyncClient(
            transport=transport, timeout=httpx.Timeout(8.0),
            follow_redirects=False, trust_env=False,
            cookies=CookieJar(policy=_NoCookies()),
            headers={"Accept": "application/json", "Accept-Encoding": "identity",
                     "User-Agent": USER_AGENT},
        )

    async def __aenter__(self) -> ExaSearch:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _once(self, query: str, limit: int) -> list[ExaResult]:
        async with self._client.stream(
            "POST", _SEARCH_URL, headers={"x-api-key": self._api_key},
            json={"query": query, "numResults": limit, "type": "auto"},
        ) as response:
            status = response.status_code
            if status != 200:
                raise ExaSearchError(_STATUS.get(status, f"Exa returned HTTP {status}."),
                                     status_code=status)
            if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise ExaSearchError("Exa returned a non-JSON response.")
            if response.headers.get("Content-Encoding", "identity").strip().lower() != "identity":
                raise ExaSearchError("Exa returned an unexpected content encoding.")
            body = bytearray()
            async for part in response.aiter_bytes(chunk_size=8192):
                body.extend(part)
                if len(body) > _MAX_BODY:
                    raise ExaSearchError("Exa response exceeded the size limit.")
        try:
            data = json.loads(body)
        except (UnicodeDecodeError, ValueError, RecursionError):
            data = None
            malformed_json = True
        else:
            malformed_json = False
        if malformed_json:
            raise ExaSearchError("Exa returned malformed JSON.")
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            raise ExaSearchError("Exa response has no result list.")
        results: list[ExaResult] = []
        for row in data["results"][:limit]:
            if not isinstance(row, dict):
                continue
            url = _link(row.get("url"))
            title = row.get("title")
            if not isinstance(title, str):
                title = ""
            if url and self._api_key not in url and self._api_key not in title:
                results.append(ExaResult(title.strip()[:240], url))
        if data["results"] and not results:
            raise ExaSearchError("Exa returned no usable result records.")
        return results

    async def search(self, query: str, *, limit: int = 3) -> list[ExaResult]:
        if not isinstance(query, str) or not query.strip() or len(query.strip()) > _MAX_QUERY:
            raise ValueError(f"query must contain 1 to {_MAX_QUERY} characters")
        query = query.strip()
        if (self._api_key in query or _AGENTREADY_SECRET.search(query)
                or any(0xD800 <= ord(ch) <= 0xDFFF for ch in query)):
            raise ValueError("Provide a valid search without credentials.")
        if type(limit) is not int or not 1 <= limit <= _MAX_RESULTS:
            raise ValueError(f"limit must be an integer from 1 to {_MAX_RESULTS}")
        if self._client.is_closed:
            raise ExaSearchError("Exa client is closed.")
        try:
            return await asyncio.wait_for(self._once(query, limit), timeout=_DEADLINE)
        except (httpx.RequestError, TimeoutError, asyncio.TimeoutError):
            pass
        raise ExaSearchError("Exa search could not be confirmed. No retry was sent.")
