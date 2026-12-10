import asyncio
import unittest

import httpx

from agentready_tools import AgentReady, AgentReadyError, __version__


class CandidateDeadlineTests(unittest.IsolatedAsyncioTestCase):
    async def test_results_preserved_when_more_evidence_cannot_finish(self):
        hits = ("verified", "slow", "never-requested")
        paths = []

        async def handler(request):
            paths.append(request.url.path)
            self.assertEqual(request.headers["user-agent"], f"AgentReadyPython/{__version__}")
            if request.url.path == "/api/search":
                return httpx.Response(200, json={"tools": [
                    {"slug": slug, "name": slug} for slug in hits
                ]})
            if request.url.path == "/tools/verified.json":
                return httpx.Response(200, json={
                    "slug": "verified",
                    "verified_access": {
                        "access": "keyless", "verified_at": "2026-12-09",
                        "example_request": "https://example.org/public-data",
                        "evidence": {"status": 200, "observed": ["data"]},
                    },
                })
            if request.url.path == "/tools/slow.json":
                await asyncio.Event().wait()
            self.fail("unexpected request")

        async with AgentReady(transport=httpx.MockTransport(handler)) as client:
            report = await client.find_candidates("public data source", timeout=0.2)
        self.assertEqual(paths, ["/api/search", "/tools/verified.json", "/tools/slow.json"])
        self.assertEqual([row.slug for row in report.verified], ["verified"])
        self.assertEqual(
            [(row.slug, row.access_reason) for row in report.unknown],
            [("slow", "deadline_exceeded"), ("never-requested", "deadline_exceeded")],
        )

    async def test_initial_search_timeout_is_not_an_empty_result(self):
        async def handler(request):
            await asyncio.Event().wait()

        async with AgentReady(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaisesRegex(AgentReadyError, "exceeded its time limit"):
                await client.find_candidates("public data", timeout=0.05)
            for invalid in (float("nan"), float("inf"), 0, True, 61):
                with self.assertRaises(ValueError):
                    await client.find_candidates("public data", timeout=invalid)
