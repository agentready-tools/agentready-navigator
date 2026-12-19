#!/usr/bin/env node
// Builds skills/agentready-navigator/references/route-index.json for `--find` v2.
// CI checks the committed index; maintainers rebuild it from complete local snapshots.
//
// Explicit local inputs (see CONTRIBUTING.md):
//   --tools      complete, unpaginated catalog JSON (tool names, descriptions, mcp flag)
//   --graph      matching graph JSON (catalog-list "solves" edges)
//   --task-dir   optional local task Markdown; otherwise fetch individual task pages
// Curated inputs kept in the repo (scripts/route-index-inputs.json):
//   lead_tools   tool-to-task edges read from a task page's Start here or lead-tool rows
//   free_tier    free_tier values checked by hand ("yes", "no", "trial", "unknown")
//   auth         extra auth labels (keyless, api_key) taken from catalog pricing text, which the catalog projection does not publish
// Output: --out (default references/route-index.json). --built-at sets the date stamp.
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { tokenize, ROUTE_INDEX_SCHEMA } from "../skills/agentready-navigator/scripts/find-v2.mjs";

const SITE = "https://agentready-tools.com";
const PROBE_UA = "AgentReadyPipelineProbe/1.0";
const CHECKED = new Set(["Start here", "Run it", "Do it now", "Do it now (no key)", "How to build and install"]);
const TOOL_LINK = /https:\/\/agentready-tools\.com\/tools\/([a-z0-9-]+)/g;

export function sectionsOf(markdown) {
  const sections = [];
  let current = { heading: "", lines: [] };
  for (const line of String(markdown || "").split("\n")) {
    const heading = line.match(/^## (.+)$/);
    if (heading) {
      if (current.heading || current.lines.length) sections.push(current);
      current = { heading: heading[1].trim(), lines: [] };
    } else current.lines.push(line);
  }
  if (current.heading || current.lines.length) sections.push(current);
  return sections;
}

// A tool linked inside a checked section is a Start here source. The catalog dump is not.
export function checkedToolLinks(markdown) {
  const found = [];
  for (const section of sectionsOf(markdown)) {
    if (!CHECKED.has(section.heading)) continue;
    const slugs = new Set([...section.lines.join("\n").matchAll(TOOL_LINK)].map((m) => m[1]));
    for (const slug of slugs) found.push({ slug, section: section.heading });
  }
  return found;
}

function authsOf(tool) {
  const blob = String(tool.description || "");
  const auths = [];
  if (/keyless|no api key|without an api key|unauthenticated|no key or registration/i.test(blob)) auths.push("keyless");
  if (/api key/i.test(blob)) auths.push("api_key");
  return auths;
}

function addTf(tf, tokens, weight) {
  for (const token of tokens) tf[token] = (tf[token] || 0) + weight;
}

export function buildRouteIndex({ tasks, pages, tools, graphEdges = [], leadTools = [], freeTier = {}, authExtra = {}, builtAt }) {
  const toolBySlug = new Map(tools.map((tool) => [tool.slug, tool]));
  // Only tasks in tasks.json can be routed by get-route.mjs, so an edge to a live task the
  // skill does not list yet would put an unroutable ID on a --find card. Those edges are dropped.
  const taskIds = new Set(tasks.map((task) => task.id));
  const edges = [];
  const seen = new Set();
  const startHere = new Set();
  function addEdge(task, slug, provenance, page, section) {
    const key = task + "|" + slug + "|" + provenance;
    if (seen.has(key) || !toolBySlug.has(slug) || !taskIds.has(task)) return;
    seen.add(key);
    edges.push({ task, slug, provenance, page, section });
  }
  for (const task of tasks) {
    const page = pages.get(task.id);
    if (!page) continue;
    for (const link of checkedToolLinks(page.markdown)) {
      startHere.add(task.id + "|" + link.slug);
      addEdge(task.id, link.slug, "start_here", page.url, link.section);
    }
  }
  for (const lead of leadTools) {
    startHere.add(lead.task + "|" + lead.slug);
    addEdge(lead.task, lead.slug, "start_here", lead.page, lead.section);
  }
  for (const raw of graphEdges) {
    const [from, rel, to] = Array.isArray(raw) ? raw : [raw.from, raw.rel, raw.to];
    if (rel !== "solves") continue;
    const slug = String(from).replace(/^tool:/, "");
    const task = String(to).replace(/^task:/, "");
    if (startHere.has(task + "|" + slug)) continue;
    addEdge(task, slug, "catalog_list", SITE + "/graph.json", "catalog list");
  }

  const docs = [];
  const df = {};
  const toolRows = [];
  let lengthSum = 0;
  for (const tool of [...tools].sort((a, b) => a.slug.localeCompare(b.slug))) {
    const tf = {};
    addTf(tf, tokenize(tool.name), 3);
    addTf(tf, tokenize(tool.slug), 2);
    addTf(tf, tokenize(tool.description), 1);
    const dl = Object.values(tf).reduce((sum, n) => sum + n, 0);
    lengthSum += dl;
    for (const term of Object.keys(tf)) df[term] = (df[term] || 0) + 1;
    docs.push({ slug: tool.slug, tf, dl });
    toolRows.push({
      slug: tool.slug,
      name: tool.name,
      mcp: tool.mcp === true,
      auth: [...new Set([...authsOf(tool), ...(authExtra[tool.slug] || [])])].sort(),
      free_tier: freeTier[tool.slug] ?? null,
    });
  }
  const N = docs.length;
  return {
    schema: ROUTE_INDEX_SCHEMA,
    built_at: builtAt,
    N,
    avgdl: N ? lengthSum / N : 0,
    df,
    tools: toolRows,
    tasks: tasks.map((task) => ({ id: task.id, label: task.label })),
    edges,
    docs,
  };
}

function arg(name, fallback) {
  const i = process.argv.indexOf(name);
  return i >= 0 ? process.argv[i + 1] : fallback;
}

async function fetchText(url) {
  const res = await fetch(url, { headers: { "User-Agent": process.env.ROUTE_INDEX_UA || PROBE_UA }, redirect: "error", signal: AbortSignal.timeout(20000) });
  if (!res.ok) throw new Error(url + " returned " + res.status);
  return res.text();
}

export function validateBuildSnapshots(catalog, graph) {
  if (!Array.isArray(catalog?.tools) || !catalog.tools.length ||
      "pagination" in catalog || "next" in catalog ||
      (Number.isInteger(catalog.count) && catalog.count !== catalog.tools.length) ||
      (Number.isInteger(catalog.total) && catalog.total !== catalog.tools.length)) {
    throw new Error("Route-index rebuild requires a complete, unpaginated tools snapshot");
  }
  const slugs = new Set();
  for (const tool of catalog.tools) {
    if (!/^[a-z0-9-]+$/.test(tool?.slug ?? "") || !String(tool.name ?? "").trim() || slugs.has(tool.slug)) {
      throw new Error("Route-index tools snapshot has invalid or repeated tool identifiers");
    }
    slugs.add(tool.slug);
  }
  if (!Array.isArray(graph?.edges) || !graph.edges.length || "pagination" in graph) {
    throw new Error("Route-index rebuild requires a complete, unpaginated graph snapshot");
  }
}

async function loadPages(tasks, taskDir, bundledDir) {
  const pages = new Map();
  for (const task of tasks) {
    const local = taskDir ? join(taskDir, task.id + ".md") : null;
    const url = SITE + "/task/" + task.id + ".md";
    try {
      pages.set(task.id, { markdown: local ? await readFile(local, "utf8") : await fetchText(url), url });
    } catch (error) {
      if (!task.bundled_only) throw error;
      const file = join(bundledDir, "local-tasks", task.id + ".md");
      pages.set(task.id, { markdown: await readFile(file, "utf8"), url: "bundled:references/local-tasks/" + task.id + ".md" });
    }
  }
  return pages;
}

async function main() {
  const root = fileURLToPath(new URL("../", import.meta.url));
  const refs = join(root, "skills/agentready-navigator/references");
  const tasks = JSON.parse(await readFile(join(refs, "tasks.json"), "utf8")).tasks;
  const inputs = JSON.parse(await readFile(arg("--inputs", join(root, "scripts/route-index-inputs.json")), "utf8"));
  const toolsPath = arg("--tools");
  const graphPath = arg("--graph");
  if (!toolsPath || toolsPath.startsWith("--") || !graphPath || graphPath.startsWith("--")) {
    throw new Error("Provide --tools and --graph paths to complete local snapshots (see CONTRIBUTING.md)");
  }
  const live = JSON.parse(await readFile(toolsPath, "utf8"));
  const graph = JSON.parse(await readFile(graphPath, "utf8"));
  validateBuildSnapshots(live, graph);
  const pages = await loadPages(tasks, arg("--task-dir"), refs);
  const index = buildRouteIndex({
    tasks,
    pages,
    tools: live.tools,
    graphEdges: graph.edges || [],
    leadTools: inputs.lead_tools || [],
    freeTier: inputs.free_tier || {},
    authExtra: inputs.auth || {},
    builtAt: arg("--built-at", new Date().toISOString().slice(0, 10)),
  });
  const out = arg("--out", join(refs, "route-index.json"));
  await writeFile(out, JSON.stringify(index));
  console.log(JSON.stringify({ out, tools: index.N, tasks: index.tasks.length, edges: index.edges.length, bytes: Buffer.byteLength(JSON.stringify(index)) }));
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  main().catch((error) => {
    console.error(String(error.message || error));
    process.exitCode = 1;
  });
}
