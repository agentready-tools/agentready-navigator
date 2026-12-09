"""Optional LangChain projection of the read-only SDK operation."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING
from urllib.parse import urlsplit, urlunsplit

if TYPE_CHECKING:
    from langchain_core.tools import BaseTool

    from .client import AgentReady, Candidate


_REASONS = frozenset({
    "recorded_example_request",
    "catalog_records_key_required",
    "no_valid_access_evidence",
    "invalid_detail_record",
    "detail_unavailable",
    "rate_limited",
    "deadline_exceeded",
})
_PUBLIC_PATH = re.compile(r"(?:/[a-zA-Z0-9._~-]{1,24})*/?")
_PUBLIC_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,22}[a-z0-9])?\.)+[a-z]{2,24}")
_SENSITIVE_SEGMENT = re.compile(
    r"(?:^|[/._-])(?:(?:api[_-]?key|token|secret|password|credential|signature|auth)"
    r"(?:$|[/._-])|(?:ar_|art_|tok_|tt_|sk[-_]|gh[pousr]_|AIza|AKIA))",
    re.IGNORECASE,
)
_OPAQUE_SEGMENT = re.compile(r"(?:[a-f0-9]{16,}|(?=[a-zA-Z0-9]{16,}$)(?=.*[A-Z])(?=.*[0-9]).+)")


def _public_endpoint(value: str | None, *, request: bool = False) -> str | None:
    """Project an ordinary HTTPS endpoint, not the recorded request or its arguments."""
    if not value or len(value) > 1500:
        return None
    if request:
        pieces = value.split(maxsplit=2)
        if len(pieces) >= 2 and pieces[0] in {"GET", "POST"}:
            value = pieces[1]
    if not value.isascii() or any(ch.isspace() or ord(ch) < 32 for ch in value):
        return None
    try:
        p = urlsplit(value)
        host = p.hostname
        if (p.scheme != "https" or not host or not _PUBLIC_HOST.fullmatch(host)
                or p.username is not None or p.password is not None
                or p.port not in (None, 443) or p.netloc.lower() not in (host, host + ":443")
                or not _PUBLIC_PATH.fullmatch(p.path)
                or any(part in {".", ".."} or _OPAQUE_SEGMENT.fullmatch(part)
                       for part in p.path.split("/"))
                or _SENSITIVE_SEGMENT.search(p.path) or _SENSITIVE_SEGMENT.search(host)):
            return None
    except ValueError:
        return None
    return urlunsplit(("https", p.netloc.lower(), p.path, "", ""))


def _candidate_row(candidate: Candidate) -> dict[str, object]:
    row: dict[str, object] = {
        "slug": candidate.slug,
        "name": candidate.name,
        "catalog": candidate.listing_url,
        "access_reason": candidate.access_reason if candidate.access_reason in _REASONS else "unknown",
    }
    if candidate.access is not None:
        evidence = {
            "checked_on": candidate.access.verified_at.isoformat(),
            "scope": "recorded_example_request",
        }
        source = _public_endpoint(candidate.access.source_url)
        if source is not None:
            evidence["evidence_source"] = source
        endpoint = _public_endpoint(candidate.access.example_request, request=True)
        if endpoint is not None:
            evidence["tested_endpoint"] = endpoint
        row["evidence"] = evidence
    return row


def make_tool(client: AgentReady) -> BaseTool:
    """Construct the optional tool without importing LangChain in base usage."""
    try:
        from langchain_core.tools import tool
    except ModuleNotFoundError as exc:
        if exc.name != "langchain_core":
            raise
        raise ModuleNotFoundError(
            "LangChain integration requires agentready-tools-client[langchain]. "
            "After publication, run python -m pip install 'agentready-tools-client[langchain]'.",
            name="langchain_core",
        ) from None

    @tool("agentready_find_candidates")
    async def find_candidates(query: str) -> dict[str, list[dict[str, object]]]:
        """Find catalog tools for a public capability query, separating proven keyless access from unknown access."""
        report = await client.find_candidates(query, no_api_key=True, limit=3)
        return {
            "keyless_for_tested_request": [_candidate_row(row) for row in report.verified],
            "access_unknown": [_candidate_row(row) for row in report.unknown],
            "requires_key": [_candidate_row(row) for row in report.excluded],
        }

    return find_candidates
