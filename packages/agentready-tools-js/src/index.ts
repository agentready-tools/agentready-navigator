/** Public, credential-free HTTP catalog client. No vendor calls or model runtime. */
const ORIGIN = 'https://agentready-tools.com';
const MAX_RESPONSE_BYTES = 128 * 1024;

export interface SearchInput {
  query: string;
  /** Maximum results; integer between 1 and 10. Default: 5. */
  limit?: number;
}

export interface SearchOptions {
  /** Defaults to global fetch. Inject for fixtures or a host's controlled transport. */
  fetch?: typeof globalThis.fetch;
  /** Optional caller cancellation, in addition to the client's eight-second deadline. */
  signal?: AbortSignal;
}

export interface CatalogTool {
  slug: string;
  name: string;
  /** AgentReady catalog entry, not a supplier endpoint or proof of usability. */
  source: string;
}

export interface SearchResult {
  count: number;
  tools: CatalogTool[];
}

export type SearchErrorCode = 'request_failed' | 'http_error' | 'unexpected_response';
export class AgentReadySearchError extends Error {
  constructor(readonly code: SearchErrorCode, message: string, readonly status?: number) {
    super(message);
    this.name = 'AgentReadySearchError';
  }
}

function unexpected(): AgentReadySearchError {
  return new AgentReadySearchError('unexpected_response', 'Unexpected AgentReady search response.');
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

async function readJson(response: Response): Promise<unknown> {
  if (!response.body) throw unexpected();
  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8', {fatal: true});
  let total = 0;
  let text = '';
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > MAX_RESPONSE_BYTES) throw unexpected();
      text += decoder.decode(value, {stream: true});
    }
    return JSON.parse(text + decoder.decode());
  } catch {
    void reader.cancel().catch(() => {});
    throw unexpected();
  } finally {
    reader.releaseLock();
  }
}

function parse(data: unknown, limit: number): SearchResult {
  if (!record(data) || !Array.isArray(data.tools) ||
      data.count !== data.tools.length || data.tools.length > limit) throw unexpected();
  const tools = data.tools.map((item: unknown): CatalogTool => {
    if (!record(item) || typeof item.slug !== 'string' || item.slug.length > 160 ||
        !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(item.slug) ||
        typeof item.name !== 'string' || !item.name.trim() || item.name.length > 250) throw unexpected();
    return {slug: item.slug, name: item.name, source: new URL('/tools/' + item.slug, ORIGIN).href};
  });
  return {count: tools.length, tools};
}

/** Find candidate tools. A successful empty search returns {count: 0, tools: []}. */
export async function searchCatalog(input: SearchInput, options: SearchOptions = {}): Promise<SearchResult> {
  if (!record(input) || typeof input.query !== 'string' || Object.keys(input).some(k => k !== 'query' && k !== 'limit')) {
    throw new TypeError('Expected a public query and optional limit.');
  }
  const query = input.query.trim();
  const limit = input.limit === undefined ? 5 : input.limit;
  if (!query || query.length > 300 || typeof limit !== 'number' || !Number.isInteger(limit) || limit < 1 || limit > 10) {
    throw new TypeError('Expected 1–300 query characters and an integer limit from 1 to 10.');
  }
  const deadline = AbortSignal.timeout(8_000);
  const signal = options.signal ? AbortSignal.any([options.signal, deadline]) : deadline;
  const url = new URL('/api/search', ORIGIN);
  url.search = new URLSearchParams({q: query, limit: String(limit)}).toString();
  let response: Response;
  try {
    signal.throwIfAborted();
    response = await (options.fetch ?? globalThis.fetch)(url, {
      method: 'GET', headers: {accept: 'application/json'}, credentials: 'omit', redirect: 'error', signal
    });
  } catch {
    throw new AgentReadySearchError('request_failed', 'AgentReady search request did not complete.');
  }
  if (!response.ok) {
    void response.body?.cancel().catch(() => {});
    throw new AgentReadySearchError('http_error', 'AgentReady search returned an HTTP error.', response.status);
  }
  return parse(await readJson(response), limit);
}
