#!/usr/bin/env python3
"""$0 deterministic benchmark for the Navigator skill path.

It does not run a model. For each benchmark task it builds two request plans
and counts hops and bytes:

  skill     the ladder in SKILL.md (bundled task list, then one narrow request)
  baseline  an agent that only knows the domain and follows /llms.txt

It also reports how often the optional keyword CLI (discover) lands on the
expected route. That is a lower bound: the skill tells the model to map
intent itself, the CLI is only a helper.

Usage:
  python3 benchmark/harness.py              # offline, uses recorded sizes
  python3 benchmark/harness.py --live       # read-only GETs, re-measures sizes
  python3 benchmark/harness.py --live --record   # also rewrite sizes file
Tokens are estimated as bytes / 4. Real model token counts need the paid
evaluation described in docs/benchmark.md.
"""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentready_gateway.discover import discover  # noqa: E402

O = "https://agentready-tools.com"
HERE = Path(__file__).resolve().parent
SIZES = HERE / "sizes.json"
SKILL_MD = ROOT / "skills" / "agentready-navigator" / "SKILL.md"
UA = "AgentReadyNavigator/0.5.1 (benchmark)"
DO = {"track-parcel": "/do/track.json?number=1Z999AA10123456784",
      "check-weather": "/do/weather.json?lat=32.08&lon=34.78&tz=Asia/Jerusalem",
      "convert-currency": "/do/currency.json?from=USD&to=ILS&amount=100"}


def search(terms, filters, limit=None):
    q = {"q": terms}
    if limit:
        q["limit"] = str(limit)
    q.update(filters or {})
    return O + "/api/search?" + urlencode(q)


def plans(task):
    e, slugs = task["expected"], task["acceptable_slugs"]
    verify = [O + "/tools/" + slugs[0] + ".md"] if slugs else []
    rung, tid = e["rung"], e.get("task_id")
    base = [O + "/llms.txt"]
    if rung == "keyless":
        return [O + DO[tid]], base + [O + "/do.md", O + DO[tid]]
    if rung == "task":
        page = O + "/task/" + tid + ".md"
        return [page] + verify, base + [O + "/task.md", page] + verify
    if rung == "card":
        # Bundled decision card answers offline; verify one pick live.
        return verify, base + [O + "/task.md", O + "/task/" + tid + ".md"] + verify
    if rung == "search":
        return ([search(e["search_terms"], e["filters"], 3)] + verify,
                base + [O + "/task.md", search(e["search_terms"], e["filters"])] + verify)
    if rung == "no_fit":
        # Skill: card excludes candidates offline, one search to look further.
        return ([search(e["search_terms"], e["filters"], 3)],
                base + [O + "/task.md", O + "/task/" + tid + ".md", search(e["search_terms"], e["filters"])])
    raise ValueError(rung)


def helper_hit(task):
    e = task["expected"]
    r = discover(task["prompt"])
    if e["rung"] == "keyless":
        return r.get("task_id") == e["task_id"] and bool(r.get("keyless_action"))
    if e["rung"] == "task":
        return r.get("task_id") == e["task_id"] and r.get("status") == "route"
    if e["rung"] == "card":
        return r.get("status") == "shortlist" and r.get("task_id") == e["task_id"]
    if e["rung"] == "no_fit":
        return r.get("status") in ("no_fit", "needs_verification", "fallback")
    return "/api/search?" in (r.get("next_discovery_url") or "")


def fetch_size(url, cache):
    if url not in cache:
        req = Request(url, headers={"User-Agent": UA, "Accept": "application/json, text/markdown, text/plain"})
        try:
            with urlopen(req, timeout=20) as resp:
                body = resp.read(2_000_000)
            cache[url] = {"bytes": len(body), "body": body}
        except Exception as exc:  # noqa: BLE001 - report, do not hide
            cache[url] = {"bytes": None, "error": type(exc).__name__, "body": b""}
    return cache[url]


def found(task, plan, cache):
    """Does an acceptable slug appear in what the skill path read?"""
    slugs = task["acceptable_slugs"]
    if not slugs:
        return None
    text = b"".join(cache.get(u, {}).get("body", b"") for u in plan if "/tools/" not in u)
    if task["expected"]["rung"] == "card":
        text += (ROOT / "skills" / "agentready-navigator" / "references" / "playbooks.json").read_bytes()
    return any(s.encode() in text for s in slugs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    tasks = json.loads((HERE / "tasks.json").read_text())["tasks"]
    recorded = json.loads(SIZES.read_text())["bytes"] if SIZES.exists() else {}
    cache = {}
    skill_body = len(SKILL_MD.read_bytes())
    rows, missing = [], set()
    for t in tasks:
        skill, base = plans(t)
        def size(urls):
            total = 0
            for u in urls:
                b = fetch_size(u, cache)["bytes"] if args.live else recorded.get(u)
                if b is None:
                    missing.add(u)
                    continue
                total += b
            return total
        s_bytes, b_bytes = size(skill), size(base)
        rows.append({"id": t["id"], "rung": t["expected"]["rung"],
                     "skill_hops": len(skill), "baseline_hops": len(base),
                     "skill_bytes": s_bytes + skill_body, "baseline_bytes": b_bytes,
                     "helper_hit": helper_hit(t),
                     "slug_found": found(t, skill, cache) if args.live else None})
    n = len(rows)
    def tot(k):
        return sum(r[k] for r in rows)
    summary = {
        "tasks": n,
        "skill_hops": tot("skill_hops"), "baseline_hops": tot("baseline_hops"),
        "skill_est_tokens": tot("skill_bytes") // 4, "baseline_est_tokens": tot("baseline_bytes") // 4,
        "skill_md_bytes_counted_per_task": skill_body,
        "helper_route_accuracy": f"{sum(r['helper_hit'] for r in rows)}/{n}",
        "missing_sizes": sorted(missing),
    }
    if args.live:
        checked = [r for r in rows if r["slug_found"] is not None]
        summary["expected_slug_found_on_skill_path"] = f"{sum(r['slug_found'] for r in checked)}/{len(checked)}"
    print(json.dumps({"summary": summary, "rows": rows}, indent=2))
    if args.live and args.record:
        SIZES.write_text(json.dumps({"measured": "live GET, see harness.py", "bytes": {u: v["bytes"] for u, v in sorted(cache.items()) if v["bytes"] is not None}}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
