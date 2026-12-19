import test from "node:test";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { readFile } from "node:fs/promises";
import { findTasks } from "../skills/agentready-navigator/scripts/get-route.mjs";
import { bm25Rank, rrf, propertyHints, answerCard, findCard, validateRouteIndex, loadRouteIndex, tokenize } from "../skills/agentready-navigator/scripts/find-v2.mjs";
import { buildRouteIndex, checkedToolLinks, validateBuildSnapshots } from "../scripts/build-route-index.mjs";
import { score, scoreNegatives, loadInputs, loadQueries } from "./find_v2_score.mjs";

const run = promisify(execFile);
const GET_ROUTE = new URL("../skills/agentready-navigator/scripts/get-route.mjs", import.meta.url).pathname;
const cli = async (...args) => {
  const r = await run("node", [GET_ROUTE, ...args]).catch((e) => e);
  return { code: r.code || 0, out: JSON.parse(r.stdout) };
};

// --- Regression gates on both fixture sets. Fixtures are copied verbatim from PR #29
// (expected.json) and PR #30 (heldout-independent.json). Floors sit a little under the
// 0.5.0 results (held-out: top-1 87.2%, recall@3 74.5%, no-match 0%, mean 436 bytes) so a
// real drop fails and a one-query wobble does not. They are convenience-sample scores,
// not production-frequency estimates. 0.5.1 (index rebuilt 2026-12-14, 435 tools) measured
// held-out top-1 85.1%, recall@3 72.3%: one query lost, now just above the floors.
test("held-out independent set (47 queries): v2 gates", async () => {
  const s = await score("heldout-independent");
  assert.equal(s.n, 47);
  // Soft mode always returns the best card, so these are the PR #31 scores.
  assert.ok(s.top1 >= 0.85, "top1 " + s.top1);
  assert.ok(s.recall3 >= 0.72, "recall@3 " + s.recall3);
  assert.equal(s.no_match, 0);
  assert.ok(s.mean_bytes <= 520, "mean bytes " + s.mean_bytes);
  assert.ok(s.flag_rate_on_correct_top1 <= 0.15, "flag cost " + s.flag_rate_on_correct_top1);
});

test("original expected set (22 headline queries): v2 gates", async () => {
  const s = await score("expected");
  assert.equal(s.n, 22);
  assert.ok(s.top1 >= 0.8, "top1 " + s.top1);
  assert.ok(s.recall3 >= 0.65, "recall@3 " + s.recall3);
  assert.equal(s.no_match, 0);
  assert.ok(s.mean_bytes <= 520, "mean bytes " + s.mean_bytes);
});

test("v2 beats the 0.5.0 ranker's task choice on the held-out set (offline matcher only)", async () => {
  const { inventory } = await loadInputs();
  const queries = await loadQueries("heldout-independent");
  const legacyTop1 = queries.filter((q) => {
    const top = findTasks(q.query, inventory, 1)[0];
    return top && top.score >= 400 && q.tasks.includes(top.id);
  }).length / queries.length;
  const v2 = await score("heldout-independent");
  assert.ok(v2.top1 > legacyTop1 + 0.3, `v2 ${v2.top1} vs legacy matcher ${legacyTop1}`);
});

test("fixtures keep their documented sizes and are not edited", async () => {
  const exp = JSON.parse(await readFile(new URL("./fixtures/find-v2/expected.json", import.meta.url), "utf8")).queries;
  const held = JSON.parse(await readFile(new URL("./fixtures/find-v2/heldout-independent.json", import.meta.url), "utf8")).queries;
  assert.equal(exp.length, 28);
  assert.equal(held.length, 47);
  assert.equal(new Set(held.map((q) => q.query.toLowerCase())).size, 47);
  const expQueries = new Set(exp.map((q) => q.query.toLowerCase()));
  assert.equal(held.filter((q) => expQueries.has(q.query.toLowerCase())).length, 0, "held-out must not repeat a dev query");
});

// --- Card shape and ranker pieces
test("card is task, up to 2 alternates, up to 5 tools, about 500 bytes", async () => {
  const { index, inventory } = await loadInputs();
  const out = findCard("weather forecast JSON without an API key", inventory, index);
  assert.equal(out.status, "lookup");
  assert.ok(out.task.id && out.task.label);
  assert.ok(out.alternates.length <= 2);
  assert.ok(out.tools.length >= 1 && out.tools.length <= 5);
  assert.ok(Buffer.byteLength(JSON.stringify(out)) <= 600);
  assert.equal(out.debug, undefined);
});

test("--find-debug shape: debug block, same card", async () => {
  const { index, inventory } = await loadInputs();
  const plain = findCard("weather forecast JSON without an API key", inventory, index);
  const dbg = findCard("weather forecast JSON without an API key", inventory, index, { debug: true });
  assert.deepEqual({ ...dbg, debug: undefined, bytes: undefined }, { ...plain, debug: undefined, bytes: undefined });
  assert.ok(Array.isArray(dbg.debug.bm25_top) && dbg.debug.hints.keyless === true);
});

test("the word mcp is never a hard filter", async () => {
  const { index, inventory } = await loadInputs();
  const withMcp = answerCard(index, inventory, "semantic scholar mcp");
  assert.ok(withMcp.card.tools.some((t) => t.slug === "semantic-scholar"), "REST-only tool must survive an mcp query");
  assert.equal(propertyHints("some mcp server").mcp, true);
});

test("no task match falls back to the task of the top tools' edges", async () => {
  const { index, inventory } = await loadInputs();
  const r = answerCard(index, inventory, "semanticscholar python");
  assert.equal(r.card.task.id, "find-research-paper");
  const fb = answerCard(index, inventory, "Open-Meteo forecast API");
  assert.ok(fb.card.task);
  const none = findCard("zzzqqq xyzzy", inventory, index);
  assert.equal(none.status, "unavailable");
  assert.equal(none.task, null);
});

test("bm25 prefers name matches and rrf is deterministic with matcher-first ties", async () => {
  const { index } = await loadInputs();
  assert.equal(bm25Rank(index, "open meteo forecast")[0].slug, "open-meteo");
  assert.deepEqual(rrf([["b"], ["a"]], ["b"]).map(([id]) => id), ["b", "a"]);
  assert.deepEqual(rrf([["b"], ["a"]]).map(([id]) => id), ["a", "b"]);
  assert.deepEqual(tokenize("Prices, QUOTES"), ["price", "quote"]);
});

test("alternative-to phrasing drops the named vendor", async () => {
  const { index, inventory } = await loadInputs();
  const r = answerCard(index, inventory, "alternative to Alpaca for market data");
  assert.ok(!r.card.tools.some((t) => t.slug === "alpaca"));
});

// --- Index validity and builder
test("builder requires explicit local snapshots and refuses paginated catalogs", async () => {
  const tools = [{ slug: "one-tool", name: "One tool" }];
  const graph = { edges: [["tool:one-tool", "solves", "task:lookup"]] };
  assert.doesNotThrow(() => validateBuildSnapshots({ tools, count: 1 }, graph));
  assert.throws(() => validateBuildSnapshots({ tools, pagination: { next: null } }, graph), /unpaginated tools snapshot/);
  assert.throws(() => validateBuildSnapshots({ tools, total: 2 }, graph), /unpaginated tools snapshot/);
  assert.throws(() => validateBuildSnapshots({ tools: [...tools, ...tools] }, graph), /repeated tool identifiers/);
  assert.throws(() => validateBuildSnapshots({ tools }, { edges: [], pagination: {} }), /unpaginated graph snapshot/);
  await assert.rejects(
    promisify(execFile)(process.execPath, [new URL("../scripts/build-route-index.mjs", import.meta.url).pathname]),
    /Provide --tools and --graph paths/,
  );
});

test("committed route-index.json is valid and covers every task and tool", async () => {
  const index = validateRouteIndex(await loadRouteIndex());
  const inventory = JSON.parse(await readFile(new URL("../skills/agentready-navigator/references/tasks.json", import.meta.url), "utf8"));
  assert.equal(index.tasks.length, inventory.tasks.length);
  assert.equal(index.docs.length, index.tools.length);
  assert.ok(index.edges.every((e) => ["start_here", "catalog_list"].includes(e.provenance)));
  assert.throws(() => validateRouteIndex({ schema: "nope" }));
});

test("builder: only checked task-page sections become start_here edges; dump links are catalog_list", () => {
  const md = "## Start here\n1. [A](https://agentready-tools.com/tools/aa) first\n## Catalog\n- [B](https://agentready-tools.com/tools/bb)\n";
  assert.deepEqual(checkedToolLinks(md), [{ slug: "aa", section: "Start here" }]);
  const index = buildRouteIndex({
    tasks: [{ id: "t1", label: "Task one" }],
    pages: new Map([["t1", { markdown: md, url: "https://x/t1.md" }]]),
    tools: [{ slug: "aa", name: "Aa", description: "Keyless access", mcp: true }, { slug: "bb", name: "Bb", description: "uses an API key" }],
    graphEdges: [["tool:aa", "solves", "task:t1"], ["tool:bb", "solves", "task:t1"], ["tool:zz", "solves", "task:t1"]],
    builtAt: "2026-12-01",
  });
  assert.deepEqual(index.edges.map((e) => e.slug + ":" + e.provenance), ["aa:start_here", "bb:catalog_list"]);
  assert.deepEqual(index.tools.find((t) => t.slug === "aa").auth, ["keyless"]);
  assert.equal(index.N, 2);
  validateRouteIndex(index);
});

test("builder: edges to live tasks that tasks.json does not list are dropped (0.5.1)", () => {
  const index = buildRouteIndex({
    tasks: [{ id: "t1", label: "Task one" }],
    pages: new Map([["t1", { markdown: "", url: "https://x/t1.md" }]]),
    tools: [{ slug: "aa", name: "Aa", description: "" }, { slug: "bb", name: "Bb", description: "" }],
    graphEdges: [["tool:aa", "solves", "task:t1"], ["tool:bb", "solves", "task:not-in-skill"]],
    leadTools: [{ task: "not-in-skill", slug: "aa", page: "https://x", section: "Start here" }],
    builtAt: "2026-12-14",
  });
  assert.deepEqual(index.edges.map((e) => e.task + ":" + e.slug), ["t1:aa"]);
  assert.equal(index.N, 2, "the tool stays searchable by BM25");
});

test("confidence: a function word never counts as an informative term, whatever its idf (0.5.1)", async () => {
  const { index, inventory } = await loadInputs();
  // Force "at" far above FLOOR_MIN_IDF, as catalog growth does over time.
  const df = { ...index.df, at: 1 };
  const signals = findCard("book a table at a karaoke bar", inventory, { ...index, df }, { debug: true }).debug.confidence;
  assert.ok(signals.bm25_informative_terms <= 1, JSON.stringify(signals));
});

test("committed route index only points at tasks listed in tasks.json", async () => {
  const { inventory, index } = await loadInputs();
  const ids = new Set(inventory.tasks.map((t) => t.id));
  assert.deepEqual([...new Set(index.edges.map((e) => e.task))].filter((id) => !ids.has(id)), []);
});

// --- CLI and the old-ranker flag
test("CLI --find returns the v2 card; --find-debug adds debug; --find-legacy runs the 0.5.0 ranker", async () => {
  const v2 = await cli("--find", "weather forecast JSON without an API key");
  assert.equal(v2.code, 0);
  assert.equal(v2.out.status, "lookup");
  assert.ok(v2.out.tools.length > 0 && !v2.out.markdown);
  const dbg = await cli("--find-debug", "weather forecast JSON without an API key");
  assert.ok(dbg.out.debug && dbg.out.bytes > 0);
  const legacy = await cli("--find-legacy", "zzzqqq xyzzy");
  assert.equal(legacy.out.reason, "no_task_match");
  assert.ok(Array.isArray(legacy.out.suggestions));
  assert.equal(legacy.out.tools, undefined);
});

// --- Confidence floor (0.5.0, issue #32)
test("negatives: most out-of-catalog queries are flagged or unavailable, none is a silent confident card by default", async () => {
  const dev = await scoreNegatives("negatives-dev");
  const held = await scoreNegatives("negatives-heldout");
  assert.equal(dev.n, 20);
  assert.equal(held.n, 20);
  assert.ok(dev.unflagged_rate <= 0.1, "dev unflagged cards " + dev.unflagged_rate);
  assert.ok(held.unflagged_rate <= 0.25, "held-out unflagged cards " + held.unflagged_rate);
  assert.ok(held.flag_rate >= 0.5, "flag must be doing the work: " + held.flag_rate);
});

test("negative fixtures do not repeat each other or the positive sets", async () => {
  const read = async (n) => JSON.parse(await readFile(new URL("./fixtures/find-v2/" + n + ".json", import.meta.url), "utf8")).queries.map((q) => q.query.toLowerCase());
  const all = [...await read("negatives-dev"), ...await read("negatives-heldout"), ...await read("expected"), ...await read("heldout-independent")];
  assert.equal(new Set(all).size, all.length);
});

test("low_confidence card: best card is still returned, with a flag and a one-line hint, about 500 bytes", async () => {
  const { index, inventory } = await loadInputs();
  const out = findCard("control a smart thermostat", inventory, index);
  assert.equal(out.status, "lookup");
  assert.equal(out.low_confidence, true);
  assert.ok(out.task && out.tools.length > 0 && out.alternates.length > 0);
  assert.ok(out.hint.length > 0 && !out.hint.includes("\n"));
  assert.ok(Buffer.byteLength(JSON.stringify(out)) <= 520);
  const dbg = findCard("control a smart thermostat", inventory, index, { debug: true });
  assert.equal(dbg.debug.confidence.confident, false);
  const { code, out: cliOut } = await cli("--find", "control a smart thermostat");
  assert.equal(cliOut.status, "lookup");
  assert.equal(cliOut.low_confidence, true);
  assert.equal(code, 0);
});

test("confident cards carry no low_confidence field", async () => {
  const { index, inventory } = await loadInputs();
  const out = findCard("stock quote api", inventory, index);
  assert.equal(out.low_confidence, undefined);
  assert.equal(out.hint, undefined);
});

test("the floor keeps alias hits, tool-name hits and two-word catalog evidence", async () => {
  const { index, inventory } = await loadInputs();
  for (const q of ["semantic scholar mcp", "stock quote api", "plaid bank accounts", "Resend transactional email API", "hosted postgres on a free plan"]) {
    assert.equal(findCard(q, inventory, index).status, "lookup", q);
  }
});

test("deploy and scheduling aliases now route (they were out-of-catalog notes in the first 0.5.0 draft)", async () => {
  const { index, inventory } = await loadInputs();
  assert.equal(findCard("host a static site", inventory, index).task.id, "deploy-website");
  assert.equal(findCard("run a scheduled job", inventory, index).task.id, "automate-a-workflow");
});

test("--find-legacy is not affected by the flag", async () => {
  const legacy = await cli("--find-legacy", "control a smart thermostat");
  assert.equal(legacy.out.low_confidence, undefined);
});
