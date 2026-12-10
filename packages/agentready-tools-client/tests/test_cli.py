import contextlib
import io
import json
import logging
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import httpx

from agentready_tools import __version__
from agentready_tools.cli import main

ACCOUNT = "ar_" + "X" * 32
ISSUED = "ar_" + "Z" * 32
EXA = "example-exa-key-fixture"
SESSION = "eyJfixture.header.signature"
CLIENT = httpx.AsyncClient


class CliTests(unittest.TestCase):
    def invoke(self, argv, *, env=None, handler=None):
        calls = []

        def route(request):
            calls.append(request)
            if handler is None:
                raise AssertionError("operation attempted without an HTTP fixture")
            return handler(request)

        def client(*args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(route)
            return CLIENT(*args, **kwargs)

        out, err = io.StringIO(), io.StringIO()
        with (
            patch.dict(os.environ, env or {}, clear=True),
            patch.object(httpx, "AsyncClient", side_effect=client),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = main(argv)
        return code, out.getvalue(), err.getvalue(), calls

    def test_search_cli_unicode_json_and_only_catalog_credential(self):
        def response(req):
            self.assertEqual(req.method, "GET")
            self.assertEqual(str(req.url.copy_with(query=None)), "https://agentready-tools.com/api/search")
            self.assertEqual(dict(req.url.params), {"q": "מזג אוויר / 東京", "limit": "5"})
            self.assertEqual(req.headers.get("X-AgentReady-Token"), ACCOUNT)
            self.assertNotIn("x-api-key", req.headers)
            return httpx.Response(200, json={"tools": [{
                "slug": "open-meteo", "name": "תוצאה", "description": ACCOUNT + " " + EXA,
            }]})

        code, raw, err, calls = self.invoke(
            ["search", "מזג אוויר / 東京", "--limit", "5"],
            env={"AGENTREADY_TOKEN": ACCOUNT, "EXA_API_KEY": EXA, "AGENTREADY_CLERK_SESSION": SESSION},
            handler=response,
        )
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(len(calls), 1)
        self.assertTrue(raw.isascii())
        data = json.loads(raw)
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["tools"][0]["name"], "תוצאה")
        self.assertEqual(data["tools"][0]["listing_url"], "https://agentready-tools.com/tools/open-meteo")
        self.assertNotIn(ACCOUNT, raw)
        self.assertNotIn(EXA, raw)

    def test_search_empty_is_success_not_failure(self):
        code, raw, err, calls = self.invoke(
            ["search", "nothing"], handler=lambda req: httpx.Response(200, json={"tools": []}),
        )
        self.assertEqual((code, json.loads(raw), err), (0, {"count": 0, "tools": []}, ""))
        self.assertNotIn("Authorization", calls[0].headers)

    def test_candidates_dates_and_keyless_default(self):
        def response(req):
            if req.url.path == "/api/search":
                return httpx.Response(200, json={"tools": [
                    {"slug": "weather", "name": "Weather"},
                    {"slug": "unknown", "name": "Unknown"},
                ]})
            if req.url.path == "/tools/weather.json":
                return httpx.Response(200, json={"slug": "weather", "verified_access": {
                    "access": "keyless", "verified_at": "2026-12-01",
                    "example_request": "GET https://weather.example/forecast",
                    "source_url": "https://weather.example/docs",
                    "evidence": {"status": 200, "observed": ["forecast"]},
                }})
            return httpx.Response(200, json={"slug": "unknown"})

        for argv, expected in (([], 1), (["--no-api-key"], 1), (["--allow-api-key"], 2)):
            with self.subTest(argv=argv):
                code, raw, err, calls = self.invoke(["candidates", "weather", *argv], handler=response)
                self.assertEqual((code, err, len(calls)), (0, "", 3))
                data = json.loads(raw)
                self.assertEqual(len(data["matches"]), expected)
                self.assertEqual(data["verified"][0]["access"]["verified_at"], "2026-12-01")
                self.assertEqual(data["unknown"][0]["slug"], "unknown")

    def test_exa_explicit_fixed_origin_and_key_no_catalog_credentials(self):
        def response(req):
            self.assertEqual(req.method, "POST")
            self.assertEqual(str(req.url), "https://api.exa.ai/search")
            self.assertEqual(req.headers.get("x-api-key"), EXA)
            self.assertNotIn("Authorization", req.headers)
            self.assertEqual(json.loads(req.content)["query"], "PDF parsing SDK")
            return httpx.Response(200, json={"results": [{"title": "Docs", "url": "https://example.com/docs"}]})

        code, raw, err, calls = self.invoke(
            ["exa-search", "PDF parsing SDK"],
            env={"EXA_API_KEY": EXA, "AGENTREADY_TOKEN": ACCOUNT, "AGENTREADY_CLERK_SESSION": SESSION},
            handler=response,
        )
        self.assertEqual((code, err, len(calls)), (0, "", 1))
        self.assertEqual(json.loads(raw), {"count": 1, "results": [{"title": "Docs", "url": "https://example.com/docs"}]})

    def test_issue_explicit_output_and_only_authorized_owner_session(self):
        def response(req):
            self.assertEqual(req.method, "POST")
            self.assertEqual(str(req.url), "https://agentready-tools.com/api/waitlist")
            self.assertEqual(req.headers.get("Authorization"), "Bearer " + SESSION)
            self.assertEqual(json.loads(req.content), {"type": "account_tokens", "action": "issue", "name": "Local agent"})
            return httpx.Response(200, json={"ok": True, "secret": ISSUED,
                                            "token": {"token_id": "tok_" + "0" * 16, "name": "Local agent"}})

        code, raw, err, calls = self.invoke(
            ["issue-key", "--name", "Local agent", "--show-secret"],
            env={"AGENTREADY_CLERK_SESSION": SESSION, "AGENTREADY_TOKEN": ACCOUNT, "EXA_API_KEY": EXA},
            handler=response,
        )
        self.assertEqual((code, err, len(calls)), (0, "", 1))
        self.assertEqual(json.loads(raw), {"token_id": "tok_" + "0" * 16, "name": "Local agent", "secret": ISSUED})
        self.assertNotIn(SESSION, raw)
        self.assertNotIn(ACCOUNT, raw)

    def test_missing_args_credentials_or_permission_never_call_network(self):
        for argv, env in [
            (["issue-key", "--name", "Local agent"], {"AGENTREADY_CLERK_SESSION": SESSION}),
            (["issue-key", "--name", "Local agent", "--show-secret"], {}),
            (["exa-search", "docs"], {}),
            (["search", "x", "--token", ACCOUNT], {}),
            (["search", "private " + ACCOUNT], {}),
            (["search", "private " + EXA], {"EXA_API_KEY": EXA}),
            (["search", "docs", "--limit", "0"], {}),
            (["candidates", "docs", "--timeout", "nan"], {}),
        ]:
            with self.subTest(argv=argv):
                code, raw, err, calls = self.invoke(argv, env=env)
                self.assertEqual((code, raw, len(calls)), (2, "", 0))
                for secret in (ACCOUNT, EXA, SESSION):
                    self.assertNotIn(secret, err)

    def test_credential_safe_network_failures_and_no_side_effect_retry(self):
        def timed_out(req):
            logging.getLogger("httpx").critical("Don't repeat: %s", SESSION)
            raise httpx.ReadTimeout(SESSION, request=req)

        root_log = io.StringIO()
        handler = logging.StreamHandler(root_log)
        logging.getLogger().addHandler(handler)
        try:
            for argv, env, message in [
                (["issue-key", "--name", "Local agent", "--show-secret"],
                 {"AGENTREADY_CLERK_SESSION": SESSION}, "Check your account key list"),
                (["exa-search", "docs"], {"EXA_API_KEY": EXA}, "No retry"),
            ]:
                code, raw, err, calls = self.invoke(argv, env=env, handler=timed_out)
                self.assertEqual((code, raw, len(calls)), (1, "", 1))
                self.assertIn(message, err)
                self.assertNotIn(SESSION, err)
        finally:
            logging.getLogger().removeHandler(handler)
        self.assertEqual(root_log.getvalue(), "")

    def test_interrupt_status(self):
        def interrupt(req):
            raise KeyboardInterrupt()

        code, raw, err, calls = self.invoke(["search", "docs"], handler=interrupt)
        self.assertEqual((code, raw, len(calls)), (130, "", 1))
        self.assertIn("Interrupted", err)

    def test_module_help_and_version(self):
        for flag in ["--help", "--version"]:
            completed = subprocess.run([sys.executable, "-m", "agentready_tools", flag],
                                       text=True, capture_output=True, timeout=15, check=True)
            self.assertEqual(completed.stderr, "")
            if flag == "--version":
                self.assertEqual(completed.stdout.strip(), __version__)
            else:
                for command in ["search", "candidates", "exa-search", "issue-key"]:
                    self.assertIn(command, completed.stdout)
