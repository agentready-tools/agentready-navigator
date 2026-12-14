import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { checkTerms, searchUrl, compactSearch, fetchSearch, USER_AGENT, requestUserAgent, MCP_FILTER_NOTE, START_HERE_NOTE, parseStartHereTools, mergeStartHere } from "../skills/agentready-navigator/scripts/search.mjs";

// Tests assume a public install unless they set the env var themselves.
delete process.env.AGENTREADY_NAVIGATOR_INTERNAL;

const inventory = JSON.parse(
  await readFile(new URL("../skills/agentready-navigator/references/tasks.json", import.meta.url), "utf8"),
);

test("searchUrl builds a bounded filtered query", () => {
  assert.equal(searchUrl("hosted browser", { mcp: true, freeTier: true, limit: 2 }),
    "https://agentready-tools.com/api/search?q=hosted+browser&limit=2&has_mcp=true&free_tier=true");
  assert.throws(() => searchUrl("x", { limit: 9 }));
});

test("checkTerms refuses private-looking input", () => {
  for (const bad of ["", "a b c d e f g h i", "me@example.com", "https://x.y", "track 1Z999AA10123456784", "token" + "Q".repeat(30)]) {
    assert.throws(() => checkTerms(bad), bad);
  }
  assert.equal(checkTerms("  pdf   tables "), "pdf tables");
});

test("compactSearch keeps a few small rows", () => {
  const big = { count: 7, tools: Array.from({ length: 5 }, (_, i) => ({ slug: "tool-" + i, name: "T" + i, category: "C", description: "d".repeat(900), mcp: i === 0, ratings: { huge: "x".repeat(5000) } })) };
  const out = compactSearch(big, 3);
  assert.equal(out.returned, 3);
  assert.equal(out.count, 7);
  assert.equal(out.tools[0].description.length, 240);
  assert.equal(out.tools[0].details, "https://agentready-tools.com/tools/tool-0.md");
  assert.ok(!("ratings" in out.tools[0]));
  assert.throws(() => compactSearch({ tools: [{ slug: "../etc" }] }));
});

test("fetchSearch sends the shared User-Agent and maps denials", async () => {
  let seen;
  const ok = async (url, init) => { seen = init; return new Response(JSON.stringify({ count: 1, tools: [{ slug: "steel", name: "Steel" }] }), { headers: { "content-type": "application/json" } }); };
  const r = await fetchSearch("hosted browser", {}, ok);
  assert.equal(seen.headers["User-Agent"], USER_AGENT);
  assert.equal(USER_AGENT, "AgentReadyNavigator/0.5.1");
  assert.equal(seen.redirect, "manual");
  assert.equal(r.status, "search_leads");
  const denied = await fetchSearch("hosted browser", {}, async () => new Response("no", { status: 429 }));
  assert.equal(denied.status, "rate_limited");
});

test("requestUserAgent stays public unless the internal env var is 1", () => {
  assert.equal(USER_AGENT, "AgentReadyNavigator/0.5.1");
  assert.equal(requestUserAgent({}), USER_AGENT);
  assert.equal(requestUserAgent({ AGENTREADY_NAVIGATOR_INTERNAL: "1" }), "AgentReadyNavigator/0.5.1 (internal)");
});

test("fetchSearch --mcp adds a local or no-MCP first-path note", async () => {
  const payload = { count: 1, tools: [{ slug: "steel", name: "Steel", mcp: true }] };
  const ok = async () => new Response(JSON.stringify(payload), { headers: { "content-type": "application/json" } });
  const withMcp = await fetchSearch("browser automation mcp", { mcp: true }, ok);
  assert.equal(withMcp.status, "search_leads");
  assert.equal(withMcp.note, MCP_FILTER_NOTE);
  assert.match(withMcp.note, /local or no-MCP/);
  assert.match(withMcp.note, /browser automation/);
  assert.match(withMcp.note, /local browser/);
  const without = await fetchSearch("browser automation mcp", {}, ok);
  assert.equal(without.note, undefined);
});


const HEALTH_START_HERE = `# How an agent can look up health information from official sources

Also asked as: medical information search, health research.

## Start here

1. **[MedlinePlus web service](https://agentready-tools.com/tools/medlineplus)** (No key): Keyword search over MedlinePlus health topics.

2. **[openFDA drug labels](https://agentready-tools.com/tools/openfda)** (No key): JSON drug label records. Without a key the limits are 240 requests a minute and 1,000 a day per IP; a free key raises the day limit to 120,000.

3. **[DailyMed web services](https://agentready-tools.com/tools/dailymed)** (No key): Current FDA drug label documents.

4. **[PubMed E-utilities](https://agentready-tools.com/tools/pubmed-eutilities)** (No key): Search and fetch of paper records.

5. **[ClinicalTrials.gov API](https://agentready-tools.com/tools/clinicaltrials-gov)** (No key): JSON records of registered studies.

6. **[Elicit](https://agentready-tools.com/tools/elicit)** (Account and paid API): A literature assistant. API and MCP require Pro or higher.

## Run it

Ignored paid tools here: [Elicit](https://agentready-tools.com/tools/elicit)
`;

test("parseStartHereTools keeps no-key Start here tools and skips a paid row", () => {
  const all = parseStartHereTools(HEALTH_START_HERE);
  assert.deepEqual(all.map((row) => row.slug), ["medlineplus", "openfda", "dailymed", "pubmed-eutilities", "clinicaltrials-gov", "elicit"]);
  const freeOnly = parseStartHereTools(HEALTH_START_HERE, { freeOnly: true });
  assert.deepEqual(freeOnly.map((row) => row.slug), ["medlineplus", "openfda", "dailymed", "pubmed-eutilities", "clinicaltrials-gov"]);
  assert.ok(!freeOnly.some((row) => row.slug === "elicit"));
});

test("fetchSearch --free-tier leads with the matching task's no-key Start here sources", async () => {
  const catalog = {
    count: 3,
    tools: [
      { slug: "elicit", name: "Elicit", category: "Health and biomedical data", description: "AI research assistant", mcp: true },
      { slug: "clinicaltrials-gov", name: "ClinicalTrials.gov API", description: "Official trials API", mcp: false },
      { slug: "open-targets", name: "Open Targets", description: "Target-disease evidence", mcp: false },
    ],
  };
  const urls = [];
  const fetchImpl = async (url) => {
    urls.push(String(url));
    if (String(url).includes("/api/search")) {
      return new Response(JSON.stringify(catalog), { headers: { "content-type": "application/json" } });
    }
    if (String(url).includes("/task/look-up-health-information.md")) {
      return new Response(HEALTH_START_HERE, { status: 200, headers: { "content-type": "text/markdown" } });
    }
    throw new Error("unexpected url " + url);
  };
  const result = await fetchSearch("health drug label clinical trial", { freeTier: true, limit: 3, inventory }, fetchImpl);
  assert.equal(result.status, "search_leads");
  assert.equal(result.start_here_task, "look-up-health-information");
  assert.deepEqual(result.tools.map((row) => row.slug), [
    "medlineplus",
    "openfda",
    "dailymed",
    "pubmed-eutilities",
    "clinicaltrials-gov",
  ]);
  assert.equal(result.tools[0].start_here, true);
  assert.equal(result.tools.find((row) => row.slug === "clinicaltrials-gov").name, "ClinicalTrials.gov API");
  assert.ok(!result.tools.some((row) => row.slug === "elicit"));
  assert.ok(!result.tools.some((row) => row.slug === "open-targets"));
  assert.match(result.note, /Start here/);
  assert.equal(result.note.includes(START_HERE_NOTE), true);
  assert.ok(urls.some((u) => u.includes("free_tier=true")));
  assert.ok(urls.some((u) => u.endsWith("/task/look-up-health-information.md")));
});

test("fetchSearch without --free-tier still leads with the task's Start here sources", async () => {
  const urls = [];
  const fetchImpl = async (url) => {
    urls.push(String(url));
    if (String(url).includes("/api/search")) {
      return new Response(JSON.stringify({ count: 1, tools: [{ slug: "elicit", name: "Elicit" }] }), { headers: { "content-type": "application/json" } });
    }
    return new Response(HEALTH_START_HERE, { status: 200, headers: { "content-type": "text/markdown" } });
  };
  const result = await fetchSearch("health drug label clinical trial", { inventory }, fetchImpl);
  assert.equal(result.start_here_task, "look-up-health-information");
  assert.equal(result.tools[0].start_here, true);
  assert.ok(result.tools.some((row) => row.slug === "elicit"));
  assert.ok(!urls.some((u) => u.includes("free_tier=true")));
});

test("fetchSearch --mcp does not fetch a task page", async () => {
  const urls = [];
  const fetchImpl = async (url) => {
    urls.push(String(url));
    return new Response(JSON.stringify({ count: 1, tools: [{ slug: "elicit", name: "Elicit" }] }), { headers: { "content-type": "application/json" } });
  };
  const result = await fetchSearch("health drug label clinical trial", { mcp: true, inventory }, fetchImpl);
  assert.deepEqual(result.tools.map((row) => row.slug), ["elicit"]);
  assert.ok(!urls.some((u) => u.includes("/task/")));
});

test("fetchSearch keeps catalog rows when the task page fails", async () => {
  const fetchImpl = async (url) => {
    if (String(url).includes("/api/search")) return new Response(JSON.stringify({ count: 1, tools: [{ slug: "elicit", name: "Elicit" }] }), { headers: { "content-type": "application/json" } });
    return new Response("nope", { status: 500 });
  };
  const result = await fetchSearch("health drug label clinical trial", { inventory }, fetchImpl);
  assert.deepEqual(result.tools.map((row) => row.slug), ["elicit"]);
});

const ANALYTICS_TASK = `# How an agent can analyze website traffic

## Start here

1. **[PostHog MCP](https://agentready-tools.com/tools/posthog-mcp)** (Account sign-in): Hosted MCP server.

2. **[Mixpanel MCP](https://agentready-tools.com/tools/mixpanel-mcp)** (Account sign-in): Hosted MCP servers.

3. **[Amplitude MCP](https://agentready-tools.com/tools/amplitude-mcp)** (Account sign-in): OAuth.

## Websites for this task
`;

test("fetchSearch 'product analytics' includes PostHog and Mixpanel from Start here", async () => {
  const fetchImpl = async (url) => {
    if (String(url).includes("/api/search")) {
      return new Response(JSON.stringify({ count: 3, tools: [{ slug: "amplitude-mcp", name: "Amplitude" }, { slug: "bigquery-mcp", name: "BigQuery" }, { slug: "dbt-mcp", name: "dbt" }] }), { headers: { "content-type": "application/json" } });
    }
    assert.ok(String(url).endsWith("/task/analyze-website-traffic.md"), String(url));
    return new Response(ANALYTICS_TASK, { status: 200, headers: { "content-type": "text/markdown" } });
  };
  const result = await fetchSearch("product analytics", { limit: 3, inventory }, fetchImpl);
  const slugs = result.tools.map((row) => row.slug);
  assert.deepEqual(slugs.slice(0, 3), ["posthog-mcp", "mixpanel-mcp", "amplitude-mcp"]);
  assert.equal(result.start_here_task, "analyze-website-traffic");
});

const CREATE_IMAGE_TASK = `# Generate an image

## Websites for this task

- [Fal](https://agentready-tools.com/sites/fal.ai) (\`fal.ai\`, not_checked)

## APIs and MCP servers in the catalog

- [Black Forest Labs (FLUX)](https://agentready-tools.com/tools/black-forest-labs) · [Official site](https://docs.bfl.ai/): API key.
- [fal.ai](https://agentready-tools.com/tools/fal-ai) · [Official site](https://fal.ai/docs) (MCP): API key.

MCP: \`search_tools({})\`.
`;

test("fetchSearch --free-tier explains an empty result when the task has no Start here block", async () => {
  const fetchImpl = async (url) => {
    if (String(url).includes("/api/search")) return new Response(JSON.stringify({ count: 0, tools: [] }), { headers: { "content-type": "application/json" } });
    assert.ok(String(url).endsWith("/task/create-image.md"), String(url));
    return new Response(CREATE_IMAGE_TASK, { status: 200, headers: { "content-type": "text/markdown" } });
  };
  const result = await fetchSearch("image generation api", { freeTier: true, limit: 3, inventory }, fetchImpl);
  assert.equal(result.status, "no_results");
  assert.equal(result.start_here_task, "create-image");
  assert.match(result.note, /Nothing here qualifies as free/);
  assert.deepEqual(result.task_candidates.map((row) => row.slug), ["black-forest-labs", "fal-ai"]);
  assert.ok(!result.tools.length);
});

test("fetchSearch --free-tier explains venture capital research the same way", async () => {
  const fetchImpl = async (url) => {
    if (String(url).includes("/api/search")) return new Response(JSON.stringify({ count: 0, tools: [] }), { headers: { "content-type": "application/json" } });
    assert.ok(String(url).endsWith("/task/research-startups.md"), String(url));
    return new Response("# Research startups and investors\n\n## APIs and MCP servers in the catalog\n\n- [Crunchbase API](https://agentready-tools.com/tools/crunchbase-api) · x\n", { status: 200, headers: { "content-type": "text/markdown" } });
  };
  const result = await fetchSearch("venture capital research", { freeTier: true, limit: 3, inventory }, fetchImpl);
  assert.equal(result.start_here_task, "research-startups");
  assert.match(result.note, /no Start here block/);
  assert.equal(result.task_candidates[0].slug, "crunchbase-api");
});

const LLM_START_HERE = `# How an agent can call or route an LLM

Also asked as: llm api, ai gateway, model routing.

## Start here

1. **[Direct API with a free tier: Google Gemini API](https://agentready-tools.com/tools/google-gemini-api)** (Free tier with an API key from Google AI Studio; paid tier by billing account): One vendor, one key.

2. **[Direct API with a free plan: Groq](https://agentready-tools.com/tools/groq)** (Free plan with an API key; Developer plan above it): One vendor, OpenAI-compatible hosted inference.

3. **[Direct API with spend limits: Anthropic Claude API](https://agentready-tools.com/tools/anthropic-claude-api)** (API key from the Claude Console; free tier not checked): One vendor with its own key.

4. **[Hosted router across many vendors: OpenRouter](https://agentready-tools.com/tools/openrouter)** (Free plan with free models, or prepaid credits; API key, OAuth or an MCP login): One key and one bill.

5. **[Managed gateway on Vercel: AI Gateway (outside the catalog)](https://vercel.com/docs/ai-gateway/pricing)** (Vercel team account; free monthly credit on a subset of models, then purchased credits): A managed gateway.

6. **[Self-hosted gateway: LiteLLM (outside the catalog)](https://docs.litellm.ai/docs/simple_proxy)** (Self-hosted; you run the server and pay each provider directly. Software pricing not checked): One OpenAI-compatible endpoint.

## Run it

Ignored.
`;

test("parseStartHereTools includes free LLM Start here rows and skips free tier not checked", () => {
  const freeOnly = parseStartHereTools(LLM_START_HERE, { freeOnly: true });
  assert.deepEqual(freeOnly.map((row) => row.slug), [
    "google-gemini-api",
    "groq",
    "openrouter",
    "ai-gateway",
    "litellm",
  ]);
  assert.ok(!freeOnly.some((row) => row.slug === "anthropic-claude-api"));
  const gateway = freeOnly.find((row) => row.slug === "ai-gateway");
  assert.equal(gateway.details, "https://vercel.com/docs/ai-gateway/pricing");
  const litellm = freeOnly.find((row) => row.slug === "litellm");
  assert.equal(litellm.details, "https://docs.litellm.ai/docs/simple_proxy");
});

test("fetchSearch --free-tier falls back to call-llm Start here when the catalog is empty", async () => {
  const urls = [];
  const fetchImpl = async (url) => {
    urls.push(String(url));
    if (String(url).includes("/api/search")) {
      return new Response(JSON.stringify({ count: 0, tools: [] }), { headers: { "content-type": "application/json" } });
    }
    if (String(url).includes("/task/call-llm.md")) {
      return new Response(LLM_START_HERE, { status: 200, headers: { "content-type": "text/markdown" } });
    }
    throw new Error("unexpected url " + url);
  };
  const result = await fetchSearch("llm gateway", { freeTier: true, limit: 3, inventory }, fetchImpl);
  assert.equal(result.status, "search_leads");
  assert.equal(result.start_here_task, "call-llm");
  assert.deepEqual(result.tools.map((row) => row.slug), [
    "google-gemini-api",
    "groq",
    "openrouter",
    "ai-gateway",
    "litellm",
  ]);
  assert.ok(result.tools.every((row) => row.start_here === true));
  assert.match(result.note, /Start here/);
  assert.ok(urls.some((u) => u.includes("free_tier=true")));
  assert.ok(urls.some((u) => u.endsWith("/task/call-llm.md")));
});

const BANK_START_HERE = `# How an agent can read bank or accounting data

Also asked as: open banking, accounting api, bank transactions.

## Start here

1. **[Example bank connector](https://agentready-tools.com/tools/example-bank-connector)** (Free tier with an API key): Fixture only, not a live catalog listing.

2. **[Example accounting API](https://agentready-tools.com/tools/example-accounting-api)** (Free plan with an API key): Fixture only, not a live catalog listing.

3. **[Example paid ledger](https://agentready-tools.com/tools/example-paid-ledger)** (API key; free tier not checked): Fixture only.

## Run it

Ignored.
`;

test("parseStartHereTools keeps free bank fixtures and skips free tier not checked", () => {
  const freeOnly = parseStartHereTools(BANK_START_HERE, { freeOnly: true });
  assert.deepEqual(freeOnly.map((row) => row.slug), [
    "example-bank-connector",
    "example-accounting-api",
  ]);
  assert.ok(!freeOnly.some((row) => row.slug === "example-paid-ledger"));
});

test("fetchSearch --free-tier falls back to read-bank-data Start here when the catalog is empty", async () => {
  const urls = [];
  const fetchImpl = async (url) => {
    urls.push(String(url));
    if (String(url).includes("/api/search")) {
      return new Response(JSON.stringify({ count: 0, tools: [] }), { headers: { "content-type": "application/json" } });
    }
    if (String(url).includes("/task/read-bank-data.md")) {
      return new Response(BANK_START_HERE, { status: 200, headers: { "content-type": "text/markdown" } });
    }
    throw new Error("unexpected url " + url);
  };
  const result = await fetchSearch("bank accounting api", { freeTier: true, limit: 3, inventory }, fetchImpl);
  assert.equal(result.status, "search_leads");
  assert.equal(result.start_here_task, "read-bank-data");
  assert.deepEqual(result.tools.map((row) => row.slug), [
    "example-bank-connector",
    "example-accounting-api",
  ]);
  assert.ok(result.tools.every((row) => row.start_here === true));
  assert.match(result.note, /Start here/);
  assert.ok(urls.some((u) => u.includes("free_tier=true")));
  assert.ok(urls.some((u) => u.endsWith("/task/read-bank-data.md")));
});

test("0.4.12: fetchSearch --free-tier uses the bundled get-stock-quote Start here when the live page is 404", async () => {
  const fetchImpl = async (url) => {
    if (String(url).includes("/api/search")) return new Response(JSON.stringify({ count: 0, tools: [] }), { headers: { "content-type": "application/json" } });
    return new Response("nope", { status: 404 });
  };
  const result = await fetchSearch("look up a stock price", { freeTier: true, limit: 3, inventory }, fetchImpl);
  assert.equal(result.start_here_task, "get-stock-quote");
  assert.deepEqual(result.tools.map((r) => r.slug), ["alpha-vantage", "marketstack"]);
});
