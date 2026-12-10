"""Offline contract tests for explicit BYOK Exa search."""
import asyncio
import json
import os
import unittest
from unittest.mock import patch

import httpx

from agentready_tools._exa import ExaResult, ExaSearch, ExaSearchError


KEY = "test-exa-key"
QUERY = "public weather documentation"


class ExaSearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_request_and_minimal_typed_result(self):
        calls = []

        def mock(req):
            calls.append(req)
            self.assertEqual(req.method, "POST")
            self.assertEqual(str(req.url), "https://api.exa.ai/search")
            self.assertEqual(req.headers["x-api-key"], KEY)
            self.assertNotIn("authorization", req.headers)
            self.assertNotIn("x-agentready-token", req.headers)
            self.assertEqual(json.loads(req.content), {"query": QUERY, "numResults": 1, "type": "auto"})
            return httpx.Response(200, json={"results": [
                {"title": "Weather docs", "url": "https://example.com/docs", "text": "not returned"},
                {"title": "Not returned", "url": "https://example.com/other"},
            ]}, headers={"Set-Cookie": "example=not_retained"})

        with patch.dict(os.environ, {"AGENTREADY_TOKEN": "ar_" + "p" * 32}):
            async with ExaSearch(api_key=KEY, transport=httpx.MockTransport(mock)) as client:
                result = await client.search(QUERY, limit=1)
                self.assertEqual(list(client._client.cookies), [])
        self.assertEqual(len(calls), 1)
        self.assertEqual(result, [ExaResult("Weather docs", "https://example.com/docs")])
        self.assertFalse(hasattr(result[0], "text"))
        self.assertNotIn(KEY, repr(client))

    async def test_status_errors_never_retry_and_do_not_echo_sensitive_data(self):
        for code in (307, 400, 401, 402, 403, 429, 503):
            with self.subTest(code=code):
                calls = []

                def mock(req):
                    calls.append(req)
                    return httpx.Response(code, json={"error": KEY + QUERY},
                                          headers={"Location": "https://example.com", "Retry-After": "0"})

                async with ExaSearch(api_key=KEY, transport=httpx.MockTransport(mock)) as client:
                    with self.assertRaises(ExaSearchError) as ctx:
                        await client.search(QUERY)
                self.assertEqual(ctx.exception.status_code, code)
                self.assertNotIn(KEY, str(ctx.exception))
                self.assertNotIn(QUERY, str(ctx.exception))
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0].url.host, "api.exa.ai")

    async def test_transport_error_and_real_deadline_are_not_retried(self):
        calls = []

        def reject(req):
            calls.append(req)
            raise httpx.ReadTimeout(KEY + QUERY, request=req)

        async with ExaSearch(api_key=KEY, transport=httpx.MockTransport(reject)) as client:
            with self.assertRaises(ExaSearchError) as ctx:
                await client.search(QUERY)
        self.assertEqual(len(calls), 1)
        self.assertIsNone(ctx.exception.__context__)

        calls.clear()

        async def stall(req):
            calls.append(req)
            await asyncio.sleep(1)

        with patch("agentready_tools._exa._DEADLINE", 0.01):
            async with ExaSearch(api_key=KEY, transport=httpx.MockTransport(stall)) as client:
                with self.assertRaises(ExaSearchError):
                    await client.search(QUERY)
        self.assertEqual(len(calls), 1)

    async def test_rejects_wrong_key_and_bad_query_without_requests(self):
        def mock(req):
            self.fail("invalid input attempted a request")

        transport = httpx.MockTransport(mock)
        for key in ("", "ar_" + "a" * 32, "art_" + "t" * 32, "Bearer key", "k" * 513,
                    "incomplete\nkey", "non-ascii-key-ñ"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                ExaSearch(api_key=key, transport=transport)
        async with ExaSearch(api_key=KEY, transport=transport) as client:
            for query in ("   ", "q" * 513, KEY + QUERY, "ar_" + "z" * 32):
                with self.subTest(query=query), self.assertRaises(ValueError):
                    await client.search(query)
            for limit in (0, -1, 11, "3", True):
                with self.subTest(limit=limit), self.assertRaises(ValueError):
                    await client.search(QUERY, limit=limit)

    async def test_empty_results_and_invalid_links(self):
        replies = [
            httpx.Response(200, json={"results": []}),
            httpx.Response(200, json={"results": [
                {"title": "Unusable", "url": "https://user:password@example.com/"},
                {"title": None, "url": "https://example.com/ok"},
            ]}),
        ]
        async with ExaSearch(api_key=KEY, transport=httpx.MockTransport(lambda req: replies.pop(0))) as client:
            self.assertEqual(await client.search(QUERY), [])
            self.assertEqual(await client.search(QUERY), [ExaResult("", "https://example.com/ok")])

    async def test_bad_shape_content_type_and_response_size(self):
        for response in (
            httpx.Response(200, json={"results": "wrong"}),
            httpx.Response(200, json={"results": [{"url": "invalid"}]}),
            httpx.Response(200, text="unexpected"),
            httpx.Response(200, content=b" " * (128 * 1024 + 1), headers={"Content-Type": "application/json"}),
            httpx.Response(200, content=b"not JSON", headers={"Content-Type": "application/json"}),
        ):
            async with ExaSearch(api_key=KEY, transport=httpx.MockTransport(lambda req: response)) as client:
                with self.assertRaises(ExaSearchError):
                    await client.search(QUERY)
