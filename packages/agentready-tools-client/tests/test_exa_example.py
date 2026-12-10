"""The default Exa example uses only a synthetic key and in-memory transport."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

_EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "exa_direct.py"


class ExaExampleTests(unittest.TestCase):
    def test_default_run_uses_neither_real_credentials_nor_network(self):
        main = runpy.run_path(str(_EXAMPLE))["main"]
        output = io.StringIO()
        sentinel = "never-use-this-configured-exa-key"
        env_type = type(os.environ)
        read_env = env_type.__getitem__

        def get_env_if_not_exa(environ, name):
            if name == "EXA_API_KEY":
                raise AssertionError("Offline example must not read EXA_API_KEY")
            return read_env(environ, name)

        with (
            patch.dict(os.environ, {"EXA_API_KEY": sentinel}),
            patch.object(env_type, "__getitem__", get_env_if_not_exa),
            patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")),
            patch("socket.socket.connect", side_effect=AssertionError("Network forbidden")),
            contextlib.redirect_stdout(output),
        ):
            main([])

        raw = output.getvalue()
        self.assertNotIn(sentinel, raw)
        self.assertNotIn("synthetic-exa-key-not-a-secret", raw)
        result = json.loads(raw)
        self.assertEqual(result["mode"], "synthetic offline fixture")
        self.assertEqual(result["results"][0], {
            "title": "Synthetic forecast documentation",
            "url": "https://weather.example/docs",
        })

    def test_help_marks_live_as_explicit_and_potentially_billable(self):
        main = runpy.run_path(str(_EXAMPLE))["main"]
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            main(["--help"])
        self.assertEqual(raised.exception.code, 0)
        text = " ".join(output.getvalue().split())
        self.assertIn("--live", text)
        self.assertIn("Exa may charge your account", text)
