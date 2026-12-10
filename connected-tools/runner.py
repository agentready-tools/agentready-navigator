"""Organization-hosted runner. Run behind a trusted TLS reverse proxy."""
import argparse
from datetime import datetime
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.error
import urllib.request
import uuid

MAX_CONFIG = 128 * 1024
MAX_UPSTREAM = 256 * 1024
STATUSES = {"READY", "RUNNING", "SUCCEEDED", "FAILED", "TIMING-OUT", "TIMED-OUT", "ABORTING", "ABORTED"}
ALIAS = re.compile(r"[a-z][a-z0-9-]{0,47}")
ACTOR = re.compile(r"(?:[A-Za-z0-9]{17}|[A-Za-z0-9_-]{1,80}~[A-Za-z0-9_-]{1,80})")
BEARER = re.compile(r"[A-Za-z0-9_-]{43,128}")
PROVIDER_KEY = re.compile(r"apify_api_[A-Za-z0-9_-]{8,224}")


class Failure(Exception):
    def __init__(self, code, http_status):
        self.code, self.http_status = code, http_status
        super().__init__(code)


class RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}), RejectRedirect())


def load_config(path):
    try:
        with path.open("rb") as f:
            raw = f.read(MAX_CONFIG + 1)
        if len(raw) > MAX_CONFIG:
            raise ValueError
        config = json.loads(raw)
        if not isinstance(config, dict) or set(config) != {"connections", "grants"}:
            raise ValueError
        if not all(isinstance(config[k], dict) for k in config):
            raise ValueError
        return config
    except (OSError, ValueError):
        raise Failure("configuration_unavailable", 503) from None


def resolve_bitwarden(bws_path, secret_id):
    access = os.environ.get("BWS_ACCESS_TOKEN")
    if not access:
        raise Failure("vault_unavailable", 503)
    try:
        proc = subprocess.run(
            [str(bws_path), "secret", "get", secret_id],
            timeout=8, check=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={"BWS_ACCESS_TOKEN": access, "HOME": str(Path.home())},
        )
        body = json.loads(proc.stdout) if len(proc.stdout) <= MAX_UPSTREAM else None
        if isinstance(body, list) and len(body) == 1:
            body = body[0]
        if not isinstance(body, dict) or body.get("id") != secret_id:
            raise ValueError
        key = body.get("value")
        if not isinstance(key, str) or not PROVIDER_KEY.fullmatch(key):
            raise ValueError
        return key
    except (OSError, subprocess.SubprocessError, ValueError):
        raise Failure("vault_unavailable", 503) from None


def timestamp(value):
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        result = datetime.fromisoformat(value)
        return result.isoformat() if result.tzinfo else None
    except ValueError:
        return None


def apify_latest_run(actor, key):
    if not ACTOR.fullmatch(actor):
        raise Failure("connection_unavailable", 503)
    url = f"https://api.apify.com/v2/actors/{actor}/runs?desc=1&limit=1"
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {key}", "Accept": "application/json"}
    )
    try:
        with DIRECT.open(request, timeout=10) as response:
            raw = response.read(MAX_UPSTREAM + 1)
        if len(raw) > MAX_UPSTREAM:
            raise ValueError
        items = json.loads(raw)["data"]["items"]
        if not isinstance(items, list) or len(items) > 1:
            raise ValueError
        if not items:
            return {"latest_run": None}
        row = items[0]
        status = row["status"]
        if status not in STATUSES:
            raise ValueError
        started = timestamp(row.get("startedAt"))
        finished = timestamp(row.get("finishedAt"))
        return {"latest_run": {"status": status, "started_at": started, "finished_at": finished}}
    except urllib.error.HTTPError as e:
        result = e.code
        e.close()
        if result in (401, 403):
            raise Failure("provider_access_denied", 502) from None
        if result == 429:
            raise Failure("provider_rate_limited", 503) from None
        raise Failure("provider_unavailable", 502) from None
    except (OSError, ValueError, KeyError, TypeError):
        raise Failure("provider_unavailable", 502) from None


def execute(config, authorization, body, resolver, provider):
    if not authorization.startswith("Bearer ") or not BEARER.fullmatch(authorization[7:]):
        raise Failure("not_authorized", 401)
    digest = hashlib.sha256(authorization[7:].encode("ascii")).hexdigest()
    grant = next((v for k, v in config["grants"].items() if hmac.compare_digest(k.encode(), digest.encode())), None)
    if not isinstance(grant, list):
        raise Failure("not_authorized", 401)
    if not isinstance(body, dict) or set(body) != {"connection"}:
        raise Failure("invalid_request", 400)
    alias = body["connection"]
    if not isinstance(alias, str) or not ALIAS.fullmatch(alias):
        raise Failure("invalid_request", 400)
    if alias not in grant:
        raise Failure("connection_not_allowed", 403)
    spec = config["connections"].get(alias)
    if not isinstance(spec, dict) or set(spec) != {"actor", "bitwarden_secret_id"}:
        raise Failure("connection_unavailable", 503)
    actor = spec["actor"]
    try:
        sid = str(uuid.UUID(spec["bitwarden_secret_id"]))
        if not isinstance(actor, str) or not ACTOR.fullmatch(actor):
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise Failure("connection_unavailable", 503) from None
    return provider(actor, resolver(sid))


def create_server(config_path, bws_path, port=8787, *, resolver=None, provider=apify_latest_run):
    if resolver is None:
        def resolver(secret_id):
            return resolve_bitwarden(bws_path, secret_id)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, format, *args):
            # Do not log agent-supplied paths, headers, arguments or upstream errors.
            pass

        def reply(self, status, body):
            payload = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            try:
                if self.path != "/v1/apify/latest-run":
                    raise Failure("not_found", 404)
                lengths = self.headers.get_all("Content-Length", [])
                if self.headers.get("Transfer-Encoding") or len(lengths) != 1:
                    raise Failure("invalid_request", 400)
                length = lengths[0]
                if not re.fullmatch(r"[0-9]{1,4}", length) or not 0 < int(length) <= 512:
                    raise Failure("invalid_request", 400)
                credentials = self.headers.get_all("Authorization", [])
                if len(credentials) != 1:
                    raise Failure("not_authorized", 401)
                body = json.loads(self.rfile.read(int(length)))
                result = execute(load_config(config_path), credentials[0], body, resolver, provider)
                self.reply(200, result)
            except Failure as exc:
                self.reply(exc.http_status, {"error": exc.code})
            except (ValueError, TimeoutError):
                self.reply(400, {"error": "invalid_request"})

    return HTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--bws", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    if not args.bws.is_absolute() or not args.bws.is_file() or not os.access(args.bws, os.X_OK):
        parser.error("--bws must point to a trusted absolute executable")
    with create_server(args.config, args.bws, args.port) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
