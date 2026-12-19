// Serves https://agentready-tools.com/<path> from a local checkout of agentready-tools-hub.
import { readFile } from "node:fs/promises";
import { join, normalize } from "node:path";
const ROOT = process.env.AR_LOCAL_ROOT;
const realFetch = globalThis.fetch;
globalThis.fetch = async (input, init) => {
  const u = new URL(typeof input === "string" ? input : input.url);
  if (u.hostname !== "agentready-tools.com") return realFetch(input, init);
  const p = normalize(decodeURIComponent(u.pathname)).replace(/^\/+/, "");
  if (p.includes("..")) return new Response("bad", { status: 400 });
  try {
    const body = await readFile(join(ROOT, p));
    const type = p.endsWith(".json") ? "application/json" : "text/markdown; charset=utf-8";
    return new Response(body, { status: 200, headers: { "content-type": type } });
  } catch { return new Response("not found", { status: 404 }); }
};
