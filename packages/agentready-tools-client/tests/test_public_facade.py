"""Test that one public import covers the Python-only workflows."""
import subprocess
import sys
import textwrap
import unittest


class PublicFacadeTests(unittest.TestCase):
    def test_one_import_can_search_and_issue_without_importing_langchain(self):
        # A clean interpreter cannot hide an eager import behind sys.modules.
        # A blocker also checks the dependency boundary when the extra is installed.
        script = textwrap.dedent("""
            import asyncio
            import importlib.abc
            import json
            import sys

            class NoLangChain(importlib.abc.MetaPathFinder):
                def find_spec(self, fullname, path=None, target=None):
                    if fullname.startswith(("langchain", "langsmith", "langgraph")):
                        raise AssertionError(f"Unexpected framework import: {fullname}")

            sys.meta_path.insert(0, NoLangChain())

            import httpx
            from agentready_tools import AgentReady

            calls = []
            secret = "ar_" + "x" * 32
            session = "demo.header.signature"
            token_id = "tok_" + "b" * 16

            def mock(request):
                assert request.url.host == "agentready-tools.com"
                assert request.url.scheme == "https"
                calls.append((request.method, request.url.path))
                if request.url.path == "/api/search":
                    assert request.headers.get("x-agentready-token") == secret
                    assert "authorization" not in request.headers
                    return httpx.Response(200, json={
                        "tools": [{"slug": "fixture-tool", "name": "Fixture Tool"}]
                    })
                assert request.url.path == "/api/waitlist"
                assert request.headers.get("authorization") == "Bearer " + session
                assert "x-agentready-token" not in request.headers
                assert json.loads(request.content) == {
                    "type": "account_tokens", "action": "issue", "name": "Facade"
                }
                return httpx.Response(200, json={
                    "ok": True, "secret": secret,
                    "token": {"token_id": token_id, "name": "Facade"},
                })

            async def check():
                key = await AgentReady.issue_account_token(
                    name="Facade", clerk_session=session, transport=httpx.MockTransport(mock)
                )
                assert key.token_id == token_id
                assert key.secret == secret
                assert secret not in repr(key)
                async with AgentReady(token=key.secret, transport=httpx.MockTransport(mock)) as client:
                    assert callable(client.as_langchain_tool)
                    result = await client.search("public forecast")
                    assert [item.slug for item in result] == ["fixture-tool"]
                assert calls == [("POST", "/api/waitlist"), ("GET", "/api/search")]

            asyncio.run(check())
        """)
        done = subprocess.run([sys.executable, "-c", script], capture_output=True,
                              text=True, check=False, timeout=10)
        self.assertEqual(done.returncode, 0, done.stderr)
