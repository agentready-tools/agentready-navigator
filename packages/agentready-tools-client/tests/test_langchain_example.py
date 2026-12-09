"""Exercise the actual LangChain tool against the package's in-memory transport."""
from builtins import __import__ as _real_import
import os
import unittest
from unittest.mock import patch

import httpx

from agentready_tools import AgentReady

class LangChainOptionalTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_extra_provides_install_hint(self):
        def optional_only(name, *args, **kwargs):
            if name == "langchain_core.tools":
                raise ModuleNotFoundError("not installed", name="langchain_core")
            return _real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=optional_only):
            async with AgentReady(transport=httpx.MockTransport(
                LangChainExampleTests.unexpected
            )) as client:
                with self.assertRaisesRegex(ModuleNotFoundError,
                                            r"agentready-tools-client\[langchain\]"):
                    client.as_langchain_tool()


class LangChainExampleTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from langchain_core.tools import tool  # noqa: F401
        except ModuleNotFoundError as err:
            if err.name != "langchain_core":
                raise
            message = "langchain-core is not installed; install the [langchain] extra"
            if os.getenv("AGENTREADY_REQUIRE_LANGCHAIN") == "1":
                raise AssertionError(message) from err
            raise unittest.SkipTest(message) from err

    async def test_schema_exposes_only_required_public_query(self):
        async with AgentReady(transport=httpx.MockTransport(self.unexpected)) as client:
            tool = client.as_langchain_tool()
            schema = tool.get_input_schema().model_json_schema()
            self.assertEqual(tool.name, "agentready_find_candidates")
            self.assertEqual(set(schema["properties"]), {"query"})
            self.assertEqual(schema["required"], ["query"])
            self.assertEqual(schema["properties"]["query"]["type"], "string")

    @staticmethod
    def unexpected(_request):
        raise AssertionError("Tool setup must not fetch anything")

    async def test_invokes_catalog_only_and_keeps_evidence_separate(self):
        from langsmith import tracing_context

        calls = []
        official = "https://weather.example/docs"
        def catalog(request):
            self.assertEqual(request.url.scheme, "https")
            self.assertEqual(request.url.host, "agentready-tools.com")
            self.assertEqual(request.method, "GET")
            self.assertNotIn("authorization", request.headers)
            self.assertNotIn("x-agentready-token", request.headers)
            calls.append(request.url.path)
            if request.url.path == "/api/search":
                self.assertEqual(request.url.params["q"], "weather forecast API")
                return httpx.Response(200, json={"tools": [
                    {"slug": "demo-weather", "name": "Demo Weather", "url": "https://weather.example"},
                    {"slug": "bad/segment", "name": "Invalid slug", "url": "https://weather.example"},
                    {"slug": "demo-forecast", "name": "Demo Forecast", "free_tier": True},
                ]})
            if request.url.path == "/tools/demo-weather.json":
                return httpx.Response(200, json={
                    "slug": "demo-weather",
                    "verified_access": {
                        "access": "keyless",
                        "verified_at": "2026-12-09",
                        "source_url": official,
                        "example_request": "https://weather.example/forecast?city=example",
                        "evidence": {"status": 200, "observed": ["forecast.temperature"]},
                    },
                })
            if request.url.path == "/tools/demo-forecast.json":
                return httpx.Response(200, json={"slug": "demo-forecast", "free_tier": True})
            self.fail("Unexpected network path in in-memory transport")

        with tracing_context(enabled=False), patch("socket.socket.connect",
                                                  side_effect=AssertionError("External socket forbidden")):
            async with AgentReady(transport=httpx.MockTransport(catalog)) as client:
                tool = client.as_langchain_tool()
                result = await tool.ainvoke({"query": "weather forecast API"})
        self.assertEqual(calls, ["/api/search", "/tools/demo-weather.json", "/tools/demo-forecast.json"])
        self.assertEqual([row["slug"] for row in result["keyless_for_tested_request"]], ["demo-weather"])
        self.assertEqual(result["keyless_for_tested_request"][0]["evidence"], {
            "checked_on": "2026-12-09", "evidence_source": official,
        })
        self.assertEqual([row["slug"] for row in result["access_unknown"]], ["demo-forecast"])
        self.assertEqual(result["requires_key"], [])
