"""Resolve generic task intent to a canonical AgentReady route."""
import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode
from .recommend import recommend, snapshot_tasks, bundled_task_ids
from urllib.request import Request, build_opener, HTTPRedirectHandler

ORIGIN = "https://agentready-tools.com"
INDEX = ORIGIN + "/task.md"
USER_AGENT = "AgentReadyNavigator/0.5.1"

def request_user_agent(env=None):
    env = os.environ if env is None else env
    if env.get("AGENTREADY_NAVIGATOR_INTERNAL") == "1":
        return USER_AGENT + " (internal)"
    return USER_AGENT


MAX_BYTES = 1024 * 1024
ROW = re.compile(r"^- \[([^\]\n]{1,200})\]\(https://agentready-tools\.com/task/([a-z0-9]+(?:-[a-z0-9]+)*)\.md\)(?:\s|$)")
# Small editorial alias set. Canonical IDs must be present in the current index.
ALIASES = {
    "extract-pdf-text": ("read PDF", "document extraction", "extract PDF text"),
    "extract-invoice-fields": ("invoice OCR", "read receipt"),
    "check-weather": ("weather forecast",),
    "convert-currency": ("exchange rate", "currency conversion"),
    "track-parcel": ("track package", "shipment status"),
    "find-news": ("latest news", "current events"),
    "find-research-paper": ("academic search", "paper search"),
    "find-flight": ("flight search",),
    "check-flight-status": ("flight tracking", "arrival status"),
    "track-flight-price": ("flight price alert", "fare tracking"),
    "find-hotel": ("hotel search",),
    "find-job": ("job search", "open roles"),
    "book-restaurant": ("restaurant reservation", "dinner booking"),
    "retrieve-drive-document": ("find Google Drive file", "retrieve drive document"),
    "update-google-sheet": ("update Google Sheet",),
    "schedule-meeting": ("create calendar event",),
    "browse-website": ("browser automation", "headless browser"),
    "build-mobile-app": ("build a mobile app",),
    "search-social-posts": ("find public social posts", "search social posts"),
}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def load_index():
    # Fetch only the fixed public index. No user prompt goes over the network.
    request = Request(INDEX, headers={"Accept": "text/markdown, text/plain", "User-Agent": request_user_agent()})
    with build_opener(NoRedirect()).open(request, timeout=12) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("task index exceeds size limit")
    return data.decode("utf-8")


def parse_index(markdown):
    # Ignore example links above the actual task inventory.
    lines = markdown.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == "## All tasks")
    except StopIteration:
        raise ValueError("task inventory heading not found") from None
    tasks = {}
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        m = ROW.match(line)
        if m:
            label, slug = m.groups()
            if slug in tasks and tasks[slug] != label:
                raise ValueError("conflicting task labels")
            tasks[slug] = label
    if not tasks:
        raise ValueError("no canonical tasks found")
    return tasks


def normalize(value):
    return " ".join(w for w in re.findall(r"[a-z0-9]+", value.casefold()) if w not in {"a", "an", "the"})


def route(tasks, query, existing_tool=False, aliases=None):
    def fallback(reason):
        return {"status": "fallback", "reason": reason, "url": INDEX}
    if existing_tool:
        return {"status": "use-existing-tool", "reason": "caller confirmed a suitable authorized tool"}
    if not isinstance(query, str) or not query.strip() or len(query) > 500:
        return fallback("empty-or-oversize")
    q = normalize(query)
    if not q:
        return fallback("no-match")
    def result(slug, match):
        if slug in bundled_task_ids():
            # No live page yet: point at the bundled Start here, not a URL that would 404.
            return {"status": "route", "task_id": slug, "label": tasks[slug],
                    "bundled_path": f"skills/agentready-navigator/references/local-tasks/{slug}.md",
                    "match": match, "discovery_only": True}
        return {"status": "route", "task_id": slug, "label": tasks[slug],
                "url": f"{ORIGIN}/task/{slug}.md", "html_url": f"{ORIGIN}/task/{slug}",
                "match": match, "discovery_only": True}
    explicit = query.strip().lower()
    if explicit in tasks:
        return result(explicit, "task-id")
    if re.search(r"\bpdf\b", q) and re.search(r"\b(tables?|invoice|receipts?)\b", q):
        return fallback("structured-document-task-needs-specific-discovery")
    hits = set()
    for slug, label in tasks.items():
        for term in (slug, label, *ALIASES.get(slug, ()), *((aliases or {}).get(slug, ()))):
            p = normalize(term)
            if p and (p == q or (" " in p and f" {p} " in f" {q} ")):
                hits.add((slug, p))
    maximal = [(slug, p) for slug, p in hits if not any(k != p and f" {p} " in f" {k} " for _, k in hits)]
    ids = {slug for slug, _ in maximal}
    if len(ids) != 1:
        return fallback("ambiguous" if ids else "no-match")
    slug = next(iter(ids))
    return result(slug, max((p for _, p in maximal), key=lambda p: (len(p), p)))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Find a relevant AgentReady task route; never executes vendor actions.")
    parser.add_argument("--index", type=Path, help="local copy of the public task index for offline use")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("route", help="resolve a generic task description or canonical task ID")
    p.add_argument("query", nargs="?", default="")
    p.add_argument("--existing-tool", action="store_true", help="caller confirms a suitable authorized tool already exists")
    sub.add_parser("tasks", help="list canonical task IDs and links")
    p = sub.add_parser("search-link", help="produce a catalog search URL locally; does not send the query")
    p.add_argument("query", help="generic non-sensitive capability search terms only")
    p = sub.add_parser("recommend", help="offline evidence-linked decision card by ID")
    p.add_argument("case_id")
    p = sub.add_parser("snapshot-route", help="route using dated bundled index, not live verification")
    p.add_argument("query")
    p = sub.add_parser("discover", help="discover a decision card or dated task route from generic intent")
    p.add_argument("query", nargs="?", default="")
    p.add_argument("--existing-tool", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "discover":
            from .discover import discover
            output = discover(args.query, args.existing_tool)
        elif args.command == "recommend":
            output = recommend(args.case_id)
        elif args.command == "snapshot-route":
            tasks, snapshot_date = snapshot_tasks()
            output = route(tasks, args.query)
            output["snapshot_date"] = snapshot_date
            output["live_verified"] = False
        elif args.command == "search-link":
            if not args.query.strip() or len(args.query) > 500:
                raise ValueError("empty or oversized query")
            output = {"status": "search-link", "url": ORIGIN + "/api/search?" + urlencode({"q": args.query}), "discovery_only": True}
        elif args.command == "route" and args.existing_tool:
            output = route({}, args.query, True)
        else:
            if args.index:
                with args.index.open("rb") as source:
                    raw = source.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise ValueError("task index exceeds size limit")
                markdown = raw.decode("utf-8")
            else:
                markdown = load_index()
            tasks = parse_index(markdown)
            output = route(tasks, args.query) if args.command == "route" else [
                {"task_id": slug, "label": label, "url": f"{ORIGIN}/task/{slug}.md"} for slug, label in tasks.items()]
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(f"agentready-gateway: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
