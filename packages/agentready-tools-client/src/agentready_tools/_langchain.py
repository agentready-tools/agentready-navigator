"""Optional LangChain projection of the read-only SDK operation."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from langchain_core.tools import BaseTool

    from .client import AgentReady, Candidate


def _candidate_row(candidate: Candidate) -> dict[str, object]:
    row: dict[str, object] = {
        "slug": candidate.slug,
        "name": candidate.name,
        "catalog": candidate.listing_url,
    }
    if candidate.access is not None:
        row["evidence"] = {
            "checked_on": candidate.access.verified_at.isoformat(),
            "evidence_source": candidate.access.source_url,
        }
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
            "For this source checkout, run python -m pip install '.[langchain]'.",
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
