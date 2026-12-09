import json
import unittest

import httpx

from agentready_tools import AccountTokenError, issue_account_token

SESSION = "header.payload.signature"
SECRET = "ar_" + "S" * 32
TOKEN_ID = "tok_" + "a" * 16
NAME = "test agent"
VALID = {"ok": True, "secret": SECRET, "token": {"token_id": TOKEN_ID, "name": NAME}}


class AccountTests(unittest.IsolatedAsyncioTestCase):
    async def test_issuance_sends_only_one_post_and_redacts_secrets(self):
        calls = []

        def handler(req):
            calls.append(req)
            self.assertEqual(req.method, "POST")
            self.assertEqual(str(req.url), "https://agentready-tools.com/api/waitlist")
            self.assertEqual(req.headers["Authorization"], f"Bearer {SESSION}")
            self.assertNotIn("Cookie", req.headers)
            self.assertNotIn("X-AgentReady-Token", req.headers)
            self.assertEqual(json.loads(req.content), {"type": "account_tokens", "action": "issue", "name": NAME})
            return httpx.Response(200, json=VALID)

        token = await issue_account_token(name=NAME, clerk_session=SESSION, transport=httpx.MockTransport(handler))
        self.assertEqual(len(calls), 1)
        self.assertEqual(token.secret, SECRET)
        self.assertEqual(token.token_id, TOKEN_ID)
        self.assertNotIn(SECRET, repr(token))
        self.assertNotIn(SECRET, str(token))
        self.assertNotIn(SESSION, repr(token))

    async def test_explicit_rejections_are_safe_and_never_retried(self):
        for status in (401, 409, 429):
            with self.subTest(status=status):
                calls = []

                def handler(req):
                    calls.append(req)
                    return httpx.Response(status, json={"echo": [SECRET, SESSION]},
                                          headers={"Retry-After": "0"})

                with self.assertRaises(AccountTokenError) as ctx:
                    await issue_account_token(name=NAME, clerk_session=SESSION, transport=httpx.MockTransport(handler))
                self.assertEqual(len(calls), 1)
                self.assertEqual(ctx.exception.status_code, status)
                self.assertFalse(ctx.exception.outcome_unknown)
                self.assertNotIn(SECRET, repr(ctx.exception))
                self.assertNotIn(SESSION, repr(ctx.exception))

    async def test_timeout_is_ambiguous_and_never_retried(self):
        calls = []

        def timed_out(req):
            calls.append(req)
            raise httpx.ReadTimeout(SECRET + SESSION, request=req)

        with self.assertRaises(AccountTokenError) as ctx:
            await issue_account_token(name=NAME, clerk_session=SESSION, transport=httpx.MockTransport(timed_out))
        self.assertEqual(len(calls), 1)
        self.assertTrue(ctx.exception.outcome_unknown)
        self.assertIsNone(ctx.exception.__context__)
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertNotIn(SESSION, str(ctx.exception))

    async def test_redirect_is_not_followed(self):
        calls = []

        def handler(req):
            calls.append(req)
            return httpx.Response(307, headers={"Location": "https://example.com"})

        with self.assertRaises(AccountTokenError) as ctx:
            await issue_account_token(name=NAME, clerk_session=SESSION, transport=httpx.MockTransport(handler))
        self.assertEqual(len(calls), 1)
        self.assertTrue(ctx.exception.outcome_unknown)
        self.assertEqual(ctx.exception.status_code, 307)

    async def test_wrong_credential_types_and_invalid_name_do_not_make_requests(self):
        def handler(req):
            self.fail("invalid input sent a request")

        transport = httpx.MockTransport(handler)
        for session in ("password", SECRET, "art_" + "t" * 32, "Bearer " + SESSION, SESSION + "\n", "x" * 8193):
            with self.subTest(session=session[:10]), self.assertRaises(ValueError):
                await issue_account_token(name=NAME, clerk_session=session, transport=transport)
        for name in ("", "z" * 61, "contains\ncontrol", SECRET, SESSION):
            with self.subTest(name=name[:10]), self.assertRaises(ValueError):
                await issue_account_token(name=name, clerk_session=SESSION, transport=transport)

    async def test_malformed_or_failed_response_does_not_leak_or_retry(self):
        replies = (
            lambda: httpx.Response(200, json={**VALID, "token": {"id": TOKEN_ID, "name": NAME}}),
            lambda: httpx.Response(200, json={**VALID, "token": {"token_id": TOKEN_ID, "name": SECRET}}),
            lambda: httpx.Response(200, json={"secret": SECRET}),
            lambda: httpx.Response(200, text=SECRET, headers={"Content-Type": "text/html"}),
            lambda: httpx.Response(200, text=SECRET, headers={"Content-Type": "application/json"}),
            lambda: httpx.Response(200, text=SECRET * 500, headers={"Content-Type": "application/json"}),
            lambda: httpx.Response(502, json={"secret": SECRET}),
        )
        for reply in replies:
            with self.subTest(reply=reply):
                calls = []

                def handler(req):
                    calls.append(req)
                    return reply()

                with self.assertRaises(AccountTokenError) as ctx:
                    await issue_account_token(name=NAME, clerk_session=SESSION, transport=httpx.MockTransport(handler))
                self.assertEqual(len(calls), 1)
                self.assertTrue(ctx.exception.outcome_unknown)
                self.assertNotIn(SECRET, str(ctx.exception))
                self.assertNotIn(SESSION, str(ctx.exception))
