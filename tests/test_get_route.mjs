import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dirname, join } from "node:path";

const helperUrl = new URL("../skills/agentready-navigator/scripts/get-route.mjs", import.meta.url);
const {
  routeUrl,
  compactRoute,
  fetchRoute,
  projectSubgraph,
  fetchSubgraph,
  resolveTaskId,
  suggestTaskIds,
  nearestTaskIds,
  findTasks,
  findRoute,
  stem,
  nearTask,
  NO_TASK_INTENTS,
  checkFindPhrase,
  requestUserAgent,
  USER_AGENT,
  FIND_EXACT_SYNONYMS,
} = await import(helperUrl.href);

// Tests assume a public install unless they set the env var themselves.
delete process.env.AGENTREADY_NAVIGATOR_INTERNAL;

const inventory = JSON.parse(
  await readFile(new URL("../skills/agentready-navigator/references/tasks.json", import.meta.url), "utf8"),
);
const knownId = inventory.tasks[0].id;

function utf8Bytes(s) {
  return Buffer.byteLength(s, "utf8");
}

function markdownPage({ includeLeadsSections = true } = {}) {
  const leads = includeLeadsSections
    ? `\n\n## Websites for this task\n\n- example.com\n\n## APIs and MCP servers in the catalog\n\n- example-api\n`
    : "";
  return `# Track a parcel\n\nIntro.\n\n## Start here\n\nDo this first.\n\n## Run it\n\nOfficial steps.\n${leads}`;
}

function okMarkdownResponse(body, { status = 200, type = "text/markdown", headers = {} } = {}) {
  const encoded = new TextEncoder().encode(body);
  return new Response(encoded, { status, headers: { "content-type": type, ...headers } });
}

function graphPayload({ id = knownId, tools = 1, total = 1, extra = {} } = {}) {
  const entry = "task:" + id;
  const nodes = [{ id: entry, type: "task", label: "Task" }];
  const edges = [];
  for (let i = 0; i < tools; i++) {
    const toolId = "tool:example-tool" + (i ? "-" + i : "");
    nodes.push({ id: toolId, type: "tool", label: "Example " + i });
    edges.push([toolId, "solves", entry]);
  }
  return {
    schema: "agentready-graph-subgraph/1",
    entry: { id: entry, matched_by: "id" },
    query: { task: id, depth: 1, limit: 10 },
    nodes,
    edges,
    counts: {
      nodes: nodes.length,
      edges: edges.length,
      tools_returned: edges.length,
      tools_total: total,
      truncated: total > edges.length,
    },
    ...extra,
  };
}

test("skill helper path resolves after rename", async () => {
  const dir = dirname(fileURLToPath(helperUrl));
  assert.ok(dir.endsWith(join("skills", "agentready-navigator", "scripts")));
});

test("routeUrl accepts a canonical inventory ID", () => {
  assert.equal(routeUrl(knownId, inventory), "https://agentready-tools.com/task/" + knownId + ".md");
});

test("routeUrl rejects unknown, invalid and hostile IDs", () => {
  const bad = [
    "not-a-real-task-id",
    "../etc/passwd",
    "https://evil.example/task",
    "task:inject",
    "a b",
    "",
    1,
  ];
  for (const id of bad) {
    assert.throws(() => routeUrl(id, inventory), /unknown canonical task ID/);
  }
  assert.equal(routeUrl("Check-Weather", inventory), "https://agentready-tools.com/task/check-weather.md");
});

test("compactRoute keeps operational sections and omits catalog leads by default", () => {
  const result = compactRoute(markdownPage());
  assert.equal(result.status, "operational_guidance");
  assert.match(result.markdown, /## Start here/);
  assert.match(result.markdown, /## Run it/);
  assert.doesNotMatch(result.markdown, /Websites for this task/);
  assert.doesNotMatch(result.markdown, /APIs and MCP servers in the catalog/);
  assert.deepEqual(result.omitted_sections, [
    "Websites for this task",
    "APIs and MCP servers in the catalog",
  ]);
  assert.equal(result.source_bytes, utf8Bytes(markdownPage()));
});

test("compactRoute includes leads when requested", () => {
  const result = compactRoute(markdownPage(), true);
  assert.match(result.markdown, /Websites for this task/);
  assert.deepEqual(result.omitted_sections, []);
});

test("compactRoute rejects missing H1 and unclosed fences", () => {
  assert.throws(() => compactRoute("no heading\n"), /expected task Markdown with an H1/);
  assert.throws(() => compactRoute("# Title\n\n```\nunterminated\n"), /unclosed Markdown fence/);
});

test("projectSubgraph accepts a bounded schema-valid payload", () => {
  const projected = projectSubgraph(graphPayload({ id: knownId, tools: 2, total: 5 }), knownId, 10);
  assert.equal(projected.status, "graph_discovery_leads");
  assert.equal(projected.entry, "task:" + knownId);
  assert.equal(projected.counts.tools_returned, 2);
  assert.equal(projected.counts.tools_total, 5);
  assert.equal(projected.counts.truncated, true);
  assert.equal(projected.nodes.length, 3);
});

test("projectSubgraph rejects schema, ID, count and type mismatches", () => {
  assert.throws(() => projectSubgraph(graphPayload({ extra: { schema: "nope" } }), knownId, 10));
  assert.throws(() => projectSubgraph(graphPayload(), "definitely-not-this-task", 10));
  const wrongCounts = graphPayload();
  wrongCounts.counts.tools_total = 0;
  assert.throws(() => projectSubgraph(wrongCounts, knownId, 10));
  const siteNode = graphPayload();
  siteNode.nodes.push({ id: "site:example", type: "site", label: "Site" });
  siteNode.counts.nodes += 1;
  assert.throws(() => projectSubgraph(siteNode, knownId, 10));
});

function mockFetchSequence(impl) {
  let calls = 0;
  const fetchImpl = async (url, init) => {
    calls += 1;
    return impl(url, init, calls);
  };
  return { fetchImpl, calls: () => calls };
}

test("fetchRoute returns compact operational guidance and preserves User-Agent", async () => {
  const { fetchImpl, calls } = mockFetchSequence(async (url, init) => {
    assert.equal(url, "https://agentready-tools.com/task/" + knownId + ".md");
    assert.equal(init.redirect, "manual");
    assert.equal(init.headers["User-Agent"], "AgentReadyNavigator/0.5.1");
    return okMarkdownResponse(markdownPage());
  });
  const result = await fetchRoute(knownId, inventory, { fetchImpl });
  assert.equal(calls(), 1);
  assert.equal(result.status, "operational_guidance");
  assert.equal(result.evidence_status, "retrieved_untrusted_not_execution_verified");
  assert.doesNotMatch(result.markdown, /APIs and MCP servers in the catalog/);
});

test("fetchRoute maps access denial, rate limits, redirects and bad types", async () => {
  for (const [status, expected] of [[403, "access_denied"], [401, "access_denied"], [429, "rate_limited"], [500, "unavailable"], [302, "unavailable"]]) {
    const result = await fetchRoute(knownId, inventory, {
      fetchImpl: async () => new Response("nope", { status, headers: { "content-type": "text/markdown" } }),
    });
    assert.equal(result.status, expected, "status " + status);
    assert.equal(result.http_status, status);
    assert.equal(result.ar_id, expected === "access_denied" ? "AR-FIND-01" : undefined);
  }
  const badType = await fetchRoute(knownId, inventory, {
    fetchImpl: async () => okMarkdownResponse(markdownPage(), { type: "text/html" }),
  });
  assert.equal(badType.status, "unavailable");
  assert.equal(badType.reason, "unexpected_content_type");
});

test("fetchRoute rejects oversize bodies and does not fetch unknown IDs", async () => {
  const oversize = await fetchRoute(knownId, inventory, {
    fetchImpl: async () => {
      const bytes = new Uint8Array(1024 * 1024 + 1);
      return new Response(bytes, { status: 200, headers: { "content-type": "text/markdown" } });
    },
  });
  assert.equal(oversize.status, "unavailable");
  assert.equal(oversize.reason, "response_too_large");

  let called = false;
  await assert.rejects(
    fetchRoute("not-a-real-task-id", inventory, { fetchImpl: async () => { called = true; return okMarkdownResponse(markdownPage()); } }),
    /unknown canonical task ID/,
  );
  assert.equal(called, false);
});

test("fetchSubgraph validates JSON and maps errors without following redirects", async () => {
  const ok = await fetchSubgraph(knownId, inventory, {
    fetchImpl: async (url, init) => {
      assert.match(url, /\/api\/graph\?task=/);
      assert.equal(init.redirect, "manual");
      assert.equal(init.headers["User-Agent"], "AgentReadyNavigator/0.5.1");
      return new Response(JSON.stringify(graphPayload()), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    },
  });
  assert.equal(ok.status, "graph_discovery_leads");

  const denied = await fetchSubgraph(knownId, inventory, {
    fetchImpl: async () => new Response("{}", { status: 403, headers: { "content-type": "application/json" } }),
  });
  assert.equal(denied.status, "access_denied");
  assert.equal(denied.ar_id, "AR-FIND-01");

  const redirected = await fetchSubgraph(knownId, inventory, {
    fetchImpl: async () => new Response("", { status: 302, headers: { location: "https://evil.example" } }),
  });
  assert.equal(redirected.status, "unavailable");
  assert.equal(redirected.http_status, 302);
});

test("resolveTaskId accepts aliases and suggests nearest IDs on a miss", () => {
  const issues = resolveTaskId("track-issues", inventory);
  assert.equal(issues.id, "track-issues");
  assert.equal(issues.match, "id");
  const underscored = resolveTaskId("track_issues", inventory);
  assert.equal(underscored.id, "track-issues");
  assert.equal(underscored.match, "alias");
  const synonym = resolveTaskId("issue tracking", inventory);
  assert.equal(synonym.id, "track-issues");
  assert.equal(synonym.match, "alias");
  assert.equal(routeUrl("track_issues", inventory), "https://agentready-tools.com/task/track-issues.md");

  assert.throws(() => resolveTaskId("not-a-real-task-id", inventory), /unknown canonical task ID/);
  try { resolveTaskId("track-issue", inventory); assert.fail("expected throw"); }
  catch (err) {
    assert.equal(err.message, "unknown canonical task ID");
    assert.ok(err.suggestions.includes("track-issues"));
  }
  const suggestions = suggestTaskIds("track-issue", inventory);
  assert.ok(suggestions.includes("track-issues"));
});

test("requestUserAgent stays public unless the internal env var is 1", () => {
  assert.equal(USER_AGENT, "AgentReadyNavigator/0.5.1");
  assert.equal(requestUserAgent({}), USER_AGENT);
  assert.equal(requestUserAgent({ AGENTREADY_NAVIGATOR_INTERNAL: "1" }), "AgentReadyNavigator/0.5.1 (internal)");
  assert.equal(requestUserAgent({ AGENTREADY_NAVIGATOR_INTERNAL: "true" }), USER_AGENT);
});

test("fetchRoute uses the canonical ID after an alias and can send the internal User-Agent", async () => {
  const seen = {};
  const previous = process.env.AGENTREADY_NAVIGATOR_INTERNAL;
  delete process.env.AGENTREADY_NAVIGATOR_INTERNAL;
  try {
    await fetchRoute("track_issues", inventory, {
      fetchImpl: async (url, init) => {
        seen.defaultUrl = url;
        seen.defaultUa = init.headers["User-Agent"];
        return new Response("# Track issues and projects\n\n## Start here\n\nHello.\n", {
          status: 200,
          headers: { "content-type": "text/markdown" },
        });
      },
    });
    assert.equal(seen.defaultUrl, "https://agentready-tools.com/task/track-issues.md");
    assert.equal(seen.defaultUa, "AgentReadyNavigator/0.5.1");
    process.env.AGENTREADY_NAVIGATOR_INTERNAL = "1";
    const result = await fetchRoute("issue tracking", inventory, {
      fetchImpl: async (url, init) => {
        seen.internalUrl = url;
        seen.internalUa = init.headers["User-Agent"];
        return new Response("# Track issues and projects\n\n## Start here\n\nHello.\n", {
          status: 200,
          headers: { "content-type": "text/markdown" },
        });
      },
    });
    assert.equal(seen.internalUrl, "https://agentready-tools.com/task/track-issues.md");
    assert.equal(seen.internalUa, "AgentReadyNavigator/0.5.1 (internal)");
    assert.equal(result.match, "alias");
    assert.equal(result.resolved_from, "issue tracking");
  } finally {
    if (previous === undefined) delete process.env.AGENTREADY_NAVIGATOR_INTERNAL;
    else process.env.AGENTREADY_NAVIGATOR_INTERNAL = previous;
  }
});


test("findTasks resolves linear create ticket to track-issues", () => {
  const hits = findTasks("linear create ticket", inventory, 4);
  assert.equal(hits[0]?.id, "track-issues");
  assert.ok(hits[0].score >= 400);
});

test("findTasks resolves text to speech to generate-speech", () => {
  const hits = findTasks("text to speech", inventory, 4);
  assert.equal(hits[0]?.id, "generate-speech");
  const ids = hits.map((h) => h.id);
  assert.ok(ids.includes("transcribe-audio") || ids.length === 1);
  assert.notEqual(hits[0]?.id, "transcribe-audio");
});

test("findTasks keeps speech to text on transcribe-audio", () => {
  const hits = findTasks("speech to text", inventory, 4);
  assert.equal(hits[0]?.id, "transcribe-audio");
});

test("findTasks resolves a wordy text-to-speech intent", () => {
  const hits = findTasks("which API should my agent use to turn text into speech", inventory, 4);
  assert.equal(hits[0]?.id, "generate-speech");
});

test("findTasks resolves hosted postgres wording to query-database", () => {
  const hits = findTasks("hosted postgres serverless database for agent app", inventory, 4);
  assert.equal(hits[0]?.id, "query-database");
  assert.ok(hits[0].score >= 400);
});

test("findTasks resolves serverless database to query-database", () => {
  const hits = findTasks("serverless database", inventory, 4);
  assert.equal(hits[0]?.id, "query-database");
  assert.ok(hits[0].score >= 400);
});

test("findTasks resolves store embeddings to store-agent-memory", () => {
  const hits = findTasks("store embeddings and retrieve later", inventory, 4);
  assert.equal(hits[0]?.id, "store-agent-memory");
  assert.ok(hits[0].score >= 400);
});

test("findTasks resolves transactional email wording to send-email-api", () => {
  const hits = findTasks("transactional email API for a Node agent app", inventory, 4);
  assert.equal(hits[0]?.id, "send-email-api");
  assert.ok(hits[0].score >= 400);
});

test("findTasks resolves welcome email to send-email-api", () => {
  const hits = findTasks("welcome email", inventory, 4);
  assert.equal(hits[0]?.id, "send-email-api");
  assert.ok(hits[0].score >= 400);
});

test("findTasks resolves take payments wording to accept-payment", () => {
  const hits = findTasks("take payments from customers", inventory, 4);
  assert.equal(hits[0]?.id, "accept-payment");
  assert.ok(hits[0].score >= 400);
});

test("findTasks resolves merchant of record to accept-payment", () => {
  const hits = findTasks("merchant of record", inventory, 4);
  assert.equal(hits[0]?.id, "accept-payment");
  assert.ok(hits[0].score >= 400);
});

test("checkFindPhrase refuses private-looking input", () => {
  assert.throws(() => checkFindPhrase("email me at user@example.com"), /private data/);
  assert.equal(checkFindPhrase("  text to speech  "), "text to speech");
});

test("findRoute fetches only the top match and lists alternate IDs", async () => {
  const seen = [];
  const result = await findRoute("linear create ticket", inventory, {
    fetchImpl: async (url) => {
      seen.push(url);
      return new Response("# Track issues and projects\n\n## Start here\n\nLinear MCP first.\n", {
        status: 200,
        headers: { "content-type": "text/markdown" },
      });
    },
  });
  assert.equal(seen.length, 1);
  assert.equal(seen[0], "https://agentready-tools.com/task/track-issues.md");
  assert.equal(result.status, "operational_guidance");
  assert.equal(result.match, "find");
  assert.equal(result.id, "track-issues");
  assert.match(result.markdown, /Start here/);
  assert.ok(Array.isArray(result.candidates));
  assert.ok(result.candidates.length <= 3);
  assert.ok(!result.candidates.some((c) => c.id === "track-issues"));
});

test("findRoute does not fetch when nothing scores well", async () => {
  let called = false;
  const result = await findRoute("zzzz not a real capability phrase", inventory, {
    fetchImpl: async () => {
      called = true;
      return new Response("nope", { status: 200, headers: { "content-type": "text/markdown" } });
    },
  });
  assert.equal(called, false);
  assert.equal(result.status, "unavailable");
  assert.equal(result.reason, "no_task_match");
  assert.ok(Array.isArray(result.suggestions) && result.suggestions.length >= 1, JSON.stringify(result.suggestions));
  const ids = new Set(inventory.tasks.map((task) => task.id));
  for (const id of result.suggestions) assert.ok(ids.has(id), id);
});

// --- 0.4.7 prep: aliases from tester dogfood ---
function findTop(phrase) {
  const hits = findTasks(phrase, inventory, 4);
  return hits[0];
}
for (const [phrase, id] of [
  ["Playwright", "browse-website"],
  ["hosted browser", "browse-website"],
  ["remote browser", "browse-website"],
  ["hosted browser that works with Playwright", "browse-website"],
  ["extract structured tables from a PDF", "extract-pdf-text"],
  ["PDF tables", "extract-pdf-text"],
  ["convert USD to ILS", "convert-currency"],
  ["currency codes", "convert-currency"],
  ["no API key currency", "convert-currency"],
  ["OAuth", "manage-identity-access"],
  ["add OAuth login", "manage-identity-access"],
  ["add login", "manage-identity-access"],
  ["add auth", "manage-identity-access"],
  ["crawl or scrape a website", "crawl-website"],
]) {
  test(`findTasks routes "${phrase}" to ${id} above the findRoute threshold`, () => {
    const top = findTop(phrase);
    assert.equal(top?.id, id);
    assert.ok(top.score >= 400, `score ${top.score}`);
  });
}

test("findRoute fetches the OAuth route instead of returning no_task_match", async () => {
  let url = "";
  const result = await findRoute("OAuth", inventory, {
    fetchImpl: async (u) => {
      url = u;
      return new Response("# Identity\n\nbody\n", { status: 200, headers: { "content-type": "text/markdown" } });
    },
  });
  assert.equal(url, "https://agentready-tools.com/task/manage-identity-access.md");
  assert.equal(result.id, "manage-identity-access");
});

test("new aliases do not steal existing routes", () => {
  assert.equal(findTop("text to speech")?.id, "generate-speech");
  assert.equal(findTop("speech to text")?.id, "transcribe-audio");
  assert.equal(findTop("transactional email API for a Node agent app")?.id, "send-email-api");
  assert.equal(findTop("welcome email")?.id, "send-email-api");
  assert.equal(findTop("take payments from customers")?.id, "accept-payment");
  assert.equal(findTop("merchant of record")?.id, "accept-payment");
  assert.equal(findTop("hosted postgres serverless database for agent app")?.id, "query-database");
  assert.notEqual(findTop("OAuth")?.id, "generate-speech");
  for (const phrase of ["convert USD to ILS", "currency codes", "no API key currency"]) {
    assert.equal(findTop(phrase)?.id, "convert-currency", phrase);
  }
});

test("suggestTaskIds does not suggest delegate-to-agent or generate-speech for OAuth", () => {
  // Inventory without the OAuth aliases, as shipped in 0.4.6.
  const stripped = {
    ...inventory,
    tasks: inventory.tasks.map((t) =>
      t.id === "manage-identity-access" ? { ...t, aliases: ["authentication setup", "access policy"] } : t),
  };
  for (const phrase of ["OAuth", "oauth", "oauth2", "xyz"]) {
    const s = suggestTaskIds(phrase, stripped);
    assert.ok(!s.includes("delegate-to-agent"), `${phrase}: ${s}`);
    assert.ok(!s.includes("generate-speech"), `${phrase}: ${s}`);
  }
  assert.deepEqual(suggestTaskIds("OAuth", stripped), []);
});

test("suggestTaskIds keeps near-miss typos working", () => {
  assert.ok(suggestTaskIds("track-issue", inventory).includes("track-issues"));
  assert.ok(suggestTaskIds("text-to-speach", inventory).includes("generate-speech"));
});

test("findTasks routes observability tracing for an LLM agent to trace-llm-app", () => {
  const top = findTop("observability tracing for an LLM agent");
  assert.equal(top?.id, "trace-llm-app");
  assert.ok(top.score >= 400);
});

// --- #786 PR B: improve-agent-harness aliases, no matcher change ---
const HARNESS_ALIASES = [
  "improve agent harness",
  "optimize coding agent setup",
  "Claude Code session optimization",
  "Codex session optimization",
  "coding session token consumption",
  "subagent work delegation",
  "CLAUDE.md instructions",
  "AGENTS.md instruction hygiene",
  "skill versus MCP choice",
  "MCP tool context overhead",
  "coding session usage analysis",
  "Claude Code lifecycle hooks",
  "coding context management",
  "parallel coding agent orchestration",
];
for (const phrase of HARNESS_ALIASES) {
  test(`findTasks routes "${phrase}" to improve-agent-harness above the findRoute threshold`, () => {
    const top = findTop(phrase);
    assert.equal(top?.id, "improve-agent-harness");
    assert.ok(top.score >= 400, `score ${top.score}`);
  });
}

const HARNESS_NEGATIVES = [
  "OAuth access token",
  "API token management",
  "auth token management",
  "ETH crypto token price",
  "write a test harness for unit tests",
  "horse harness",
  "buy a dog harness",
  "call Gemini API",
  "trace my LLM app",
  "reduce token usage in my app",
  "reduce token usage",
  "install a local CLI I already selected",
  "set up git hooks",
  "webhook setup",
];
for (const phrase of HARNESS_NEGATIVES) {
  test(`"${phrase}" does not route to improve-agent-harness`, async () => {
    const top = findTop(phrase);
    assert.ok(!(top?.id === "improve-agent-harness" && top.score >= 400), `top ${top?.id} ${top?.score}`);
    const urls = [];
    await findRoute(phrase, inventory, {
      fetchImpl: async (url) => {
        urls.push(String(url));
        return okMarkdownResponse(markdownPage());
      },
    });
    assert.ok(!urls.some((u) => u.includes("improve-agent-harness")), urls.join(", "));
  });
}

// --- 0.4.9: scanned PDF / OCR aliases, always-on suggestions, funnel route ---
assert.equal(FIND_EXACT_SYNONYMS.scan, "extract-pdf-text");

const PDF_PHRASES = [
  "extract text from a scanned PDF",
  "scanned PDF",
  "scan",
  "OCR",
  "image to text",
  "PDF text",
];
for (const phrase of PDF_PHRASES) {
  test(`findTasks routes "${phrase}" to extract-pdf-text above the findRoute threshold`, () => {
    const top = findTop(phrase);
    assert.equal(top?.id, "extract-pdf-text", JSON.stringify(findTasks(phrase, inventory, 4)));
    assert.ok(top.score >= 400, `score ${top.score}`);
  });
}

const PDF_NEGATIVES = ["scan a website", "port scan"];
for (const phrase of PDF_NEGATIVES) {
  test(`"${phrase}" does not route to extract-pdf-text`, async () => {
    const top = findTop(phrase);
    assert.ok(!(top?.id === "extract-pdf-text" && top.score >= 400), `top ${top?.id} ${top?.score}`);
    const urls = [];
    await findRoute(phrase, inventory, {
      fetchImpl: async (url) => {
        urls.push(String(url));
        return okMarkdownResponse(markdownPage());
      },
    });
    assert.ok(!urls.some((u) => u.includes("extract-pdf-text")), urls.join(", "));
  });
}

test("invoice OCR still routes to extract-invoice-fields", () => {
  const top = findTop("invoice OCR");
  assert.equal(top?.id, "extract-invoice-fields");
  assert.ok(top.score >= 400, `score ${top.score}`);
});

test("findRoute always includes nearest suggestions on no_task_match", async () => {
  const result = await findRoute("zzzz not a real capability phrase", inventory, {
    fetchImpl: async () => { throw new Error("should not fetch"); },
  });
  assert.equal(result.reason, "no_task_match");
  assert.ok(result.suggestions.length >= 1);
  assert.deepEqual(result.suggestions, nearestTaskIds("zzzz not a real capability phrase", inventory));
});

const FUNNEL_PHRASES = [
  "measure agent traffic funnel and conversion",
  "traffic funnel",
  "conversion funnel",
];
for (const phrase of FUNNEL_PHRASES) {
  test(`findTasks routes "${phrase}" to analyze-website-traffic above the findRoute threshold`, () => {
    const top = findTop(phrase);
    assert.equal(top?.id, "analyze-website-traffic", JSON.stringify(findTasks(phrase, inventory, 4)));
    assert.ok(top.score >= 400, `score ${top.score}`);
  });
}

test("currency conversion still routes to convert-currency", () => {
  const top = findTop("currency conversion");
  assert.equal(top?.id, "convert-currency");
  assert.ok(top.score >= 400, `score ${top.score}`);
});

const HEALTH_PHRASES = [
  "health drug label clinical trial",
  "drug label",
  "clinical trial",
];
for (const phrase of HEALTH_PHRASES) {
  test(`findTasks routes "${phrase}" to look-up-health-information above the findRoute threshold`, () => {
    const top = findTop(phrase);
    assert.equal(top?.id, "look-up-health-information", JSON.stringify(findTasks(phrase, inventory, 4)));
    assert.ok(top.score >= 400, `score ${top.score}`);
  });
}

const LLM_PHRASES = [
  "llm gateway",
  "gateway",
  "router",
  "llm router",
];
for (const phrase of LLM_PHRASES) {
  test(`findTasks routes "${phrase}" to call-llm above the findRoute threshold`, () => {
    const top = findTop(phrase);
    assert.equal(top?.id, "call-llm", JSON.stringify(findTasks(phrase, inventory, 4)));
    assert.ok(top.score >= 400, `score ${top.score}`);
  });
}

const LLM_NEGATIVES = ["payment gateway", "wifi router", "network router"];
for (const phrase of LLM_NEGATIVES) {
  test(`"${phrase}" does not route to call-llm`, async () => {
    const top = findTop(phrase);
    assert.ok(!(top?.id === "call-llm" && top.score >= 400), `top ${top?.id} ${top?.score}`);
    const urls = [];
    await findRoute(phrase, inventory, {
      fetchImpl: async (url) => {
        urls.push(String(url));
        return okMarkdownResponse(markdownPage());
      },
    });
    assert.ok(!urls.some((u) => u.includes("call-llm")), urls.join(", "));
  });
}

const BANK_PHRASES = [
  "bank accounting api",
  "bank accounting",
  "accounting api",
];
for (const phrase of BANK_PHRASES) {
  test(`findTasks routes "${phrase}" to read-bank-data above the findRoute threshold`, () => {
    const top = findTop(phrase);
    assert.equal(top?.id, "read-bank-data", JSON.stringify(findTasks(phrase, inventory, 4)));
    assert.ok(top.score >= 400, `score ${top.score}`);
  });
}

// --- 0.4.11: Cursor feedback aliases ---
for (const [phrase, id] of [
  ["read crypto prices and onchain data", "find-crypto-data"],
  ["research a company for venture investment", "research-startups"],
  ["analyze website or product usage", "analyze-website-traffic"],
  ["product analytics", "analyze-website-traffic"],
  ["find a design asset", "find-design-assets"],
]) {
  test(`findTasks maps "${phrase}" to ${id}`, () => {
    const top = findTasks(phrase, inventory, 4)[0];
    assert.equal(top?.id, id, JSON.stringify(top));
    assert.ok(top.score >= 400);
  });
}

for (const [phrase, notId] of [
  ["payment gateway", "find-crypto-data"],
  ["send a company announcement email", "research-startups"],
  ["generate a design mockup image", "find-design-assets"],
  ["stock trading api", "find-crypto-data"],
  ["crawl a website for pricing", "analyze-website-traffic"],
]) {
  test(`findTasks does not send "${phrase}" to ${notId}`, () => {
    const top = findTasks(phrase, inventory, 4)[0];
    assert.notEqual(top?.id, notId, JSON.stringify(top));
  });
}

// --- 0.4.12: get-stock-quote and broader matching ---
const FOUR_CURSOR = [
  ["look up a stock price", "get-stock-quote"],
  ["get a stock quote", "get-stock-quote"],
  ["share price", "get-stock-quote"],
  ["ticker price", "get-stock-quote"],
  ["stock market data", "get-stock-quote"],
  ["find a design asset", "find-design-assets"],
  ["find design assets", "find-design-assets"],
  ["analyze website or product usage", "analyze-website-traffic"],
  ["analyze website usage", "analyze-website-traffic"],
  ["read crypto prices and onchain data", "find-crypto-data"],
  ["stock trading api", "check-brokerage-account"],
];
for (const [phrase, id] of FOUR_CURSOR) {
  test(`0.4.12: "${phrase}" routes to ${id}`, () => {
    const top = findTasks(phrase, inventory, 4)[0];
    assert.equal(top?.id, id, JSON.stringify(findTasks(phrase, inventory, 4)));
    assert.ok(top.score >= 400);
  });
}

test("0.4.12: there is no stock no-task entry any more", () => {
  assert.ok(!NO_TASK_INTENTS.some((n) => n.pattern.test("look up a stock price")));
});

test("0.4.12: findRoute serves the bundled Start here for get-stock-quote when the live page is 404", async () => {
  const urls = [];
  const result = await findRoute("look up a stock price", inventory, {
    fetchImpl: async (url) => { urls.push(String(url)); return new Response("not found", { status: 404 }); },
  });
  assert.equal(result.status, "operational_guidance");
  assert.equal(result.id, "get-stock-quote");
  assert.match(result.source, /^bundled:references\/local-tasks\/get-stock-quote\.md$/);
  assert.equal(result.live_http_status, 404);
  assert.match(result.markdown, /Alpha Vantage/);
  assert.match(result.markdown, /Marketstack/);
  assert.match(result.markdown, /checked 2026-12-01/);
  assert.deepEqual(urls, ["https://agentready-tools.com/task/get-stock-quote.md"]);
});

test("0.4.12: the bundled stock page makes no invented claims and has no dashes", async () => {
  const md = await readFile(new URL("../skills/agentready-navigator/references/local-tasks/get-stock-quote.md", import.meta.url), "utf8");
  assert.ok(!/[\u2013\u2014]/.test(md));
  assert.ok(!/https:\/\/agentready-tools\.com\/task\/get-stock-quote/.test(md));
  for (const needle of ["25 API requests per day", "100 requests per month", "not checked"]) assert.ok(md.includes(needle), needle);
});

test("0.4.12: a live get-stock-quote page wins over the bundled one", async () => {
  const live = "# Live stock page\n\n## Start here\n\n1. **[X](https://agentready-tools.com/tools/alpaca)** (No key): live.\n";
  const result = await fetchRoute("get-stock-quote", inventory, { fetchImpl: async () => new Response(live, { status: 200, headers: { "content-type": "text/markdown" } }) });
  assert.match(result.markdown, /Live stock page/);
  assert.equal(result.source, "https://agentready-tools.com/task/get-stock-quote.md");
});

test("0.4.12: other tasks do not fall back to a bundled page on 404", async () => {
  const result = await fetchRoute("create-image", inventory, { fetchImpl: async () => new Response("nope", { status: 404 }) });
  assert.equal(result.status, "unavailable");
  assert.equal(result.http_status, 404);
});

test("0.4.12: light stemming meets plural and singular forms", () => {
  assert.equal(stem("assets"), "asset");
  assert.equal(stem("prices"), "price");
  assert.equal(stem("categories"), "category");
  assert.equal(stem("access"), "access");
  assert.equal(findTasks("stock quotes", inventory, 1)[0]?.id, "get-stock-quote");
});

test("0.4.12: near-match fallback returns a unique task with a hint", async () => {
  const inv = { tasks: [
    { id: "analyze-website-traffic", label: "Analyze website traffic", aliases: [] },
    { id: "browse-website", label: "Browse and act on a website", aliases: [] },
  ] };
  assert.equal(nearTask("measure website usage", inv)?.id, "analyze-website-traffic");
  assert.ok((findTasks("measure website usage", inv, 1)[0]?.score ?? 0) < 400);
  const result = await findRoute("measure website usage", inv, {
    fetchImpl: async () => new Response("# T\n\n## Start here\n\n1. x\n", { status: 200, headers: { "content-type": "text/markdown" } }),
  });
  assert.equal(result.match, "near");
  assert.equal(result.id, "analyze-website-traffic");
  assert.match(result.hint, /Nearest task by word overlap/);
});

for (const phrase of ["payment gateway", "send a company announcement email", "generate a design mockup image", "market research report", "weather in paris"]) {
  test(`0.4.12: "${phrase}" is not taken by the near-match fallback or stock quote`, () => {
    assert.equal(nearTask(phrase, inventory), null);
    assert.notEqual(findTasks(phrase, inventory, 1)[0]?.id, "get-stock-quote");
  });
}

test("0.4.12: crypto market data stays on find-crypto-data", () => {
  assert.equal(findTasks("crypto market data", inventory, 1)[0]?.id, "find-crypto-data");
});

test("findRoute still routes stock trading api to check-brokerage-account", async () => {
  const result = await findRoute("stock trading api", inventory, {
    fetchImpl: async () => new Response("# Check a brokerage account or place a trade\n\n## APIs and MCP servers in the catalog\n", { status: 200, headers: { "content-type": "text/markdown" } }),
  });
  assert.equal(result.id, "check-brokerage-account");
});

// --- 0.4.13: brand and use-case aliases from Cursor dogfood ---
const THIRTEEN = [
  ["semantic scholar mcp", "find-research-paper"],
  ["semanticscholar python", "find-research-paper"],
  ["search arxiv preprints", "find-research-paper"],
  ["arxiv papers", "find-research-paper"],
  ["research papers", "find-research-paper"],
  ["paper trading", "check-brokerage-account"],
  ["figma components", "find-design-assets"],
  ["connect a bank account", "read-bank-data"],
  ["plaid bank accounts", "read-bank-data"],
  ["plaid", "read-bank-data"],
  ["figma", "find-design-assets"],
  ["arxiv", "find-research-paper"],
  ["semantic scholar", "find-research-paper"],
];
for (const [phrase, id] of THIRTEEN) {
  test(`0.4.13: "${phrase}" is an alias hit for ${id}`, () => {
    const top = findTasks(phrase, inventory, 4)[0];
    assert.equal(top?.id, id, JSON.stringify(findTasks(phrase, inventory, 4)));
    assert.ok(top.score >= 700, String(top.score));
  });
}

test("0.4.13: findRoute returns match find (not near) for the research and bank phrases", async () => {
  for (const phrase of ["arxiv papers", "search arxiv preprints", "research papers", "plaid bank accounts", "connect a bank account"]) {
    const r = await findRoute(phrase, inventory, { fetchImpl: async () => new Response("# T\n\n## Start here\n\n1. x\n", { status: 200, headers: { "content-type": "text/markdown" } }) });
    assert.equal(r.match, "find", phrase);
  }
});

test("0.4.13: paper trading does not go to research, and paper searches do not go to brokerage", () => {
  assert.notEqual(findTasks("paper trading", inventory, 1)[0]?.id, "find-research-paper");
  for (const phrase of ["research papers", "find a research paper", "paper search", "summarize research papers", "arxiv papers"]) {
    assert.notEqual(findTasks(phrase, inventory, 1)[0]?.id, "check-brokerage-account", phrase);
  }
  assert.equal(findTasks("summarize research papers", inventory, 1)[0]?.id, "synthesize-research");
});

test("0.4.13: semantic scholar queries carry a dated REST note, other queries do not", async () => {
  const fetchImpl = async () => new Response("# T\n\n## Start here\n\n1. x\n", { status: 200, headers: { "content-type": "text/markdown" } });
  const r = await findRoute("semantic scholar mcp", inventory, { fetchImpl });
  assert.equal(r.notes?.length, 1);
  assert.match(r.notes[0].text, /REST API/);
  assert.equal(r.notes[0].source, "https://www.semanticscholar.org/product/api");
  assert.equal(r.notes[0].checked, "2026-12-01");
  assert.ok(!/[\u2013\u2014]/.test(r.notes[0].text));
  assert.equal((await findRoute("semanticscholar python", inventory, { fetchImpl })).notes?.length, 1);
  assert.equal((await findRoute("arxiv papers", inventory, { fetchImpl })).notes, undefined);
});

test("0.4.13: scan a website is a near hit on crawl-website, never extract-pdf-text", async () => {
  const r = await findRoute("scan a website", inventory, { fetchImpl: async () => new Response("# T\n\n## Start here\n\n1. x\n", { status: 200, headers: { "content-type": "text/markdown" } }) });
  assert.equal(r.match, "near");
  assert.equal(r.id, "crawl-website");
  assert.match(r.hint, /ready a site is for agents/);
  assert.notEqual(findTasks("scan a website", inventory, 1)[0]?.id, "extract-pdf-text");
  for (const phrase of ["scan a PDF", "scanned document", "scan"]) {
    assert.equal(findTasks(phrase, inventory, 1)[0]?.id, "extract-pdf-text", phrase);
  }
});

test("0.4.13: a brand listed by two tasks does not grab either one", () => {
  const inv = { tasks: [
    { id: "task-a", label: "Alpha thing", aliases: [], brands: ["acme", "solo a"] },
    { id: "task-b", label: "Beta thing", aliases: [], brands: ["acme", "solo b"] },
  ] };
  assert.equal(findTasks("acme", inv, 4).length, 0);
  assert.equal(findTasks("solo a", inv, 4)[0]?.id, "task-a");
  assert.equal(findTasks("use solo b please", inv, 4)[0]?.id, "task-b");
  // a brand never outranks a real alias hit
  const inv2 = { tasks: [
    { id: "pay", label: "Accept payment", aliases: ["accept payments"], brands: [] },
    { id: "bank", label: "Read bank data", aliases: [], brands: ["plaid"] },
  ] };
  assert.equal(findTasks("accept payments with plaid", inv2, 2)[0]?.id, "pay");
});

test("0.4.13: shared real brands (gocardless) are not alias hits for either task", () => {
  const top = findTasks("gocardless", inventory, 4)[0];
  assert.ok(!top || top.score < 700, JSON.stringify(top));
});

test("0.4.13: brands match whole words only", () => {
  assert.ok((findTasks("plaidly", inventory, 1)[0]?.score ?? 0) < 400);
  assert.equal(findTasks("stock trading api", inventory, 1)[0]?.id, "check-brokerage-account");
});

test("0.4.13: tasks.json brands and notes stay clean", () => {
  for (const t of inventory.tasks) {
    for (const b of t.brands || []) assert.match(b, /^[a-z0-9 ]+$/, b);
    for (const n of t.notes || []) {
      assert.ok(n.text && n.source?.startsWith("https://") && /^\d{4}-\d{2}-\d{2}$/.test(n.checked));
      assert.ok(!/[\u2013\u2014]/.test(n.text));
    }
  }
});
