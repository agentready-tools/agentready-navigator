import unittest
from datetime import date
from unittest.mock import patch

import httpx

from agentready_tools import AgentReady, AgentReadyError

ACCOUNT_TOKEN = "ar_" + "z" * 36


def tool(slug):
    return {"slug": slug, "name": slug.title(), "url": "https://example.com",
            "free_tier": {"available": True}}


def evidence(access="keyless", *, status=200):
    return {"access": access, "verified_at": "2026-11-25",
            "source_url": "https://example.com/docs", "api_base": "https://example.com",
            "example_request": "https://example.com/api/example",
            "evidence": {"status": status, "observed": ["test.field"]}}


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_search_rank_validation_and_credential_scope(self):
        calls = []

        def handler(req):
            calls.append(req)
            self.assertEqual(req.url.host, "agentready-tools.com")
            self.assertEqual(req.url.scheme, "https")
            self.assertEqual(req.url.path, "/api/search")
            self.assertEqual(dict(req.url.params), {"q": "forecast API", "limit": "5"})
            self.assertEqual(req.headers.get("X-AgentReady-Token"), ACCOUNT_TOKEN)
            self.assertNotIn(ACCOUNT_TOKEN, str(req.url))
            return httpx.Response(200, json={"tools": [tool("forecast-a"), tool("../unsafe"),
                                                        tool("forecast-a"), tool("forecast-b")]})

        async with AgentReady(token=ACCOUNT_TOKEN, transport=httpx.MockTransport(handler)) as client:
            results = await client.search(" forecast API ", limit=5)
        self.assertEqual([row.slug for row in results], ["forecast-a", "forecast-b"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(results[0].listing_url, "https://agentready-tools.com/tools/forecast-a")
        self.assertEqual(results[0].access_status, "not_checked")
        with self.assertRaisesRegex(AgentReadyError, "closed"):
            await client.search("again")

    async def test_distinguishes_keyless_unknown_and_key_required(self):
        calls = []

        def handler(req):
            calls.append(req.url.path)
            if req.url.path == "/api/search":
                self.assertEqual(req.headers["X-AgentReady-Token"], ACCOUNT_TOKEN)
                return httpx.Response(200, json={"tools": [tool("free"), tool("keyless"),
                                                            tool("requires-key"), tool("thin-evidence"),
                                                            tool("wrong-product"), tool("not-found")]})
            self.assertNotIn("X-AgentReady-Token", req.headers)
            slug = req.url.path.rsplit("/", 1)[-1][:-5]
            items = {"keyless": evidence(), "requires-key": evidence("free_key"),
                     "thin-evidence": evidence(status=404), "wrong-product": evidence()}
            if slug == "not-found":
                return httpx.Response(404)
            return httpx.Response(200, headers={"Content-Type": "application/ld+json"},
                                  json={"slug": slug if slug != "wrong-product" else "other",
                                        "verified_access": items.get(slug)})

        async with AgentReady(token=ACCOUNT_TOKEN, transport=httpx.MockTransport(handler)) as client:
            report = await client.find_candidates("test", no_api_key=True, limit=6)
        self.assertEqual([row.slug for row in report.matches], ["keyless"])
        self.assertEqual([row.slug for row in report.unknown],
                         ["free", "thin-evidence", "wrong-product", "not-found"])
        self.assertEqual([row.slug for row in report.excluded], ["requires-key"])
        self.assertEqual(report.verified[0].access.verified_at, date(2026, 11, 25))
        self.assertEqual(report.verified[0].access.status_code, 200)
        self.assertEqual(report.verified[0].access.api_base, "https://example.com")
        self.assertEqual(report.verified[0].access.evidence_scope, "recorded_example_request")
        self.assertEqual(report.unknown[2].access_reason, "invalid_detail_record")
        self.assertEqual(len(calls), 7)

    async def test_malformed_keyless_evidence_cannot_pass(self):
        for malformed in [
            {**evidence(), "verified_at": "2026-02-31"},
            {**evidence(), "example_request": "no identifiable operation"},
            {**evidence(), "evidence": {"status": 200, "observed": [""]}},
            {**evidence(), "access": ["keyless"]},
        ]:
            with self.subTest(malformed=malformed):
                def handler(req):
                    if req.url.path == "/api/search":
                        return httpx.Response(200, json={"tools": [tool("free")]})
                    return httpx.Response(200, json={"slug": "free", "verified_access": malformed})

                async with AgentReady(transport=httpx.MockTransport(handler)) as client:
                    report = await client.find_candidates("public")
                self.assertEqual(report.matches, ())
                self.assertEqual([item.slug for item in report.unknown], ["free"])

    async def test_without_constraint_preserves_server_rank_order(self):
        def handler(req):
            if req.url.path == "/api/search":
                return httpx.Response(200, json={"tools": [tool("first"), tool("second")]})
            return httpx.Response(404)

        async with AgentReady(transport=httpx.MockTransport(handler)) as client:
            report = await client.find_candidates("test", no_api_key=False)
        self.assertEqual([row.slug for row in report.matches], ["first", "second"])
        self.assertEqual(report.matches, report.unknown)
        self.assertFalse(report.verified)

    async def test_no_redirect_and_token_not_in_exception(self):
        urls = []

        def handler(req):
            urls.append(str(req.url))
            return httpx.Response(302, headers={"Location": "https://example.com/"})

        async with AgentReady(token=ACCOUNT_TOKEN, transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(AgentReadyError) as ctx:
                await client.search("search")
        self.assertEqual(ctx.exception.status_code, 302)
        self.assertNotIn(ACCOUNT_TOKEN, str(ctx.exception))
        self.assertEqual(len(urls), 1)

    async def test_no_implicit_token_or_temporary_token_replay(self):
        def handler(req):
            self.assertNotIn("X-AgentReady-Token", req.headers)
            return httpx.Response(200, json={"tools": []},
                                  headers={"X-AgentReady-Token": "art_" + "x" * 32})

        with patch.dict("os.environ", {"AGENTREADY_TOKEN": ACCOUNT_TOKEN}):
            async with AgentReady(transport=httpx.MockTransport(handler)) as client:
                self.assertEqual(await client.search("public"), [])
                self.assertEqual(await client.search("next"), [])
        with self.assertRaises(ValueError):
            AgentReady(token="art_" + "x" * 32)

    async def test_retries_429_once_only_when_wait_is_bounded(self):
        calls = 0

        def handler(req):
            nonlocal calls
            calls += 1
            return httpx.Response(429, headers={"Retry-After": "0"})

        async with AgentReady(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(AgentReadyError) as ctx:
                await client.search("public")
        self.assertEqual(ctx.exception.status_code, 429)
        self.assertEqual(calls, 2)

        calls = 0

        def long_delay(req):
            nonlocal calls
            calls += 1
            return httpx.Response(429, headers={"Retry-After": "30"})

        async with AgentReady(transport=httpx.MockTransport(long_delay)) as client:
            with self.assertRaises(AgentReadyError) as ctx:
                await client.search("public")
        self.assertEqual(ctx.exception.retry_after, 30.0)
        self.assertEqual(calls, 1)

    async def test_rate_limited_detail_preserves_unchecked_leads_without_more_requests(self):
        calls = []

        def handler(req):
            calls.append(req.url.path)
            if req.url.path == "/api/search":
                return httpx.Response(200, json={"tools": [tool("first"), tool("second")]})
            return httpx.Response(429, headers={"Retry-After": "30"})

        async with AgentReady(transport=httpx.MockTransport(handler)) as client:
            report = await client.find_candidates("public")
        self.assertEqual(calls, ["/api/search", "/tools/first.json"])
        self.assertEqual([a.slug for a in report.unknown], ["first", "second"])

    async def test_malformed_oversized_and_non_json_responses(self):
        for reply in [
            lambda: httpx.Response(200, json={"results": []}),
            lambda: httpx.Response(200, json={"tools": [None]}),
            lambda: httpx.Response(200, content="invalid", headers={"Content-Type": "application/json"}),
            lambda: httpx.Response(200, content=" " * 513_000, headers={"Content-Type": "application/json"}),
            lambda: httpx.Response(200, text="sign in", headers={"Content-Type": "text/html"}),
        ]:
            with self.subTest(reply=reply):
                async with AgentReady(transport=httpx.MockTransport(lambda req: reply())) as client:
                    with self.assertRaises(AgentReadyError):
                        await client.search("public")

    async def test_invalid_input_does_not_call_server(self):
        def handler(req):
            self.fail("invalid input made a request")

        async with AgentReady(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(ValueError):
                await client.search("  ")
            with self.assertRaises(ValueError):
                await client.search("public", limit=True)
            with self.assertRaises(ValueError):
                await client.find_candidates("public", no_api_key=1)
