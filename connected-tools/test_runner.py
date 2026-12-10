from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

import runner

TOKEN = "not-an-org-secret_" + "z" * 43
SID = "01234567-89ab-4def-8123-456789abcdef"
KEY1 = "apify_api_fixtureTokenOne"
KEY2 = "apify_api_fixtureTokenTwo"


class FakeApify:
    tokens = None

    def __init__(self):
        self.tokens = []

    def open(self, req, *, timeout):
        self.tokens.append(req.get_header("Authorization"))
        assert req.full_url == "https://api.apify.com/v2/actors/example~approved/runs?desc=1&limit=1"
        assert req.get_method() == "GET"
        payload = {"data": {"items": [{"status": "SUCCEEDED", "startedAt": "2026-01-03T17:00:00Z",
                                       "untrusted": KEY1, "token": KEY2}]}}
        return io.BytesIO(json.dumps(payload).encode())


@contextmanager
def service():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        exe = tmp / "bws"
        sid = repr(SID)
        exe.write_text(
            "#!/usr/bin/python3\nimport json, os, pathlib, sys\n"
            f"assert sys.argv[1:] == ['secret', 'get', {sid}]\n"
            "f = pathlib.Path(os.environ['BWS_ACCESS_TOKEN'])\n"
            "if not f.exists(): print('private vault error details', file=sys.stderr); sys.exit(1)\n"
            f"print(json.dumps([{{'id': {sid}, 'value': f.read_text()}}]))\n"
        )
        exe.chmod(0o700)
        fake_vault = tmp / "fake-vault"
        fake_vault.write_text(KEY1)
        digest = hashlib.sha256(TOKEN.encode()).hexdigest()
        path = tmp / "config.json"
        config = {"connections": {"approved": {"actor": "example~approved", "bitwarden_secret_id": SID}},
                  "grants": {digest: ["approved"]}}
        path.write_text(json.dumps(config))
        provider = FakeApify()
        with patch.dict(os.environ, {"BWS_ACCESS_TOKEN": str(fake_vault)}), patch.object(runner, "DIRECT", provider):
            with runner.create_server(path, exe, port=0) as server:
                thread = threading.Thread(target=server.serve_forever)
                thread.start()
                try:
                    yield server.server_port, fake_vault, provider, path, config
                finally:
                    server.shutdown()
                    thread.join()


def request(port, body, token=TOKEN):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/apify/latest-run",
                                data=json.dumps(body).encode(),
                                headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            assert r.headers["Cache-Control"] == "no-store"
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        with e:
            return e.code, json.load(e)


class RunnerTests(unittest.TestCase):
    def test_full_flow_and_rotation_without_redeploying(self):
        with service() as (port, vault, provider, _, _):
            expected = {"latest_run": {"status": "SUCCEEDED", "started_at": "2026-01-03T17:00:00+00:00",
                                       "finished_at": None}}
            self.assertEqual(request(port, {"connection": "approved"}), (200, expected))
            vault.write_text(KEY2)
            self.assertEqual(request(port, {"connection": "approved"}), (200, expected))
            self.assertEqual(provider.tokens, ["Bearer " + KEY1, "Bearer " + KEY2])

    def test_revocation_on_next_request(self):
        with service() as (port, _, provider, path, config):
            self.assertEqual(request(port, {"connection": "approved"})[0], 200)
            config["grants"].clear()
            path.write_text(json.dumps(config))
            self.assertEqual(request(port, {"connection": "approved"}), (401, {"error": "not_authorized"}))
            self.assertEqual(len(provider.tokens), 1)

    def test_forbidden_inputs_never_touch_vault_or_provider(self):
        with service() as (port, vault, provider, _, _):
            vault.unlink()
            self.assertEqual(request(port, {"connection": "approved"}, token="s" * 43)[0], 401)
            self.assertEqual(request(port, {"connection": "another"})[0], 403)
            self.assertEqual(request(port, {"connection": "approved", "actor": "https://example.test/"})[0], 400)
            self.assertEqual(request(port, {"connection": "../approved"})[0], 400)
            self.assertEqual(provider.tokens, [])

    def test_missing_vault_response_does_not_leak_raw_error(self):
        with service() as (port, vault, provider, _, _):
            vault.unlink()
            self.assertEqual(request(port, {"connection": "approved"}), (503, {"error": "vault_unavailable"}))
            self.assertEqual(provider.tokens, [])

    def test_redirect_not_followed(self):
        self.assertIsNone(runner.RejectRedirect().redirect_request(None, None, 302, "", {}, "https://example.test"))

    def test_malformed_vault_value_not_sent(self):
        with service() as (port, vault, provider, _, _):
            vault.write_text("apify_api_example\r\n")
            self.assertEqual(request(port, {"connection": "approved"}), (503, {"error": "vault_unavailable"}))
            self.assertEqual(provider.tokens, [])

    def test_provider_denial_not_returned_as_raw_body(self):
        with patch.object(runner.DIRECT, "open", side_effect=urllib.error.HTTPError(
                "https://api.apify.com", 403, "fixture message", {}, io.BytesIO(KEY1.encode()))):
            with self.assertRaisesRegex(runner.Failure, "^provider_access_denied$"):
                runner.apify_latest_run("example~approved", KEY1)


if __name__ == "__main__":
    unittest.main()
