import assert from 'node:assert/strict';
import test from 'node:test';
import {AgentReadySearchError, searchCatalog} from '../dist/index.js';

const result = {count:1, tools:[{slug:'example-api',name:'Example API',url:'https://example.invalid/'}]};
const good = {query:'PDF & OCR'};
const reply = (payload) => async () => Response.json(payload);

test('uses fixed origin and read-only transport, never forwards third-party URLs', async () => {
  const x = await searchCatalog({query:' PDF & OCR '}, {fetch: async (url, init) => {
    assert.equal(url.origin, 'https://agentready-tools.com');
    assert.equal(url.pathname, '/api/search');
    assert.equal(url.searchParams.get('q'), 'PDF & OCR');
    assert.equal(url.searchParams.get('limit'), '5');
    assert.deepEqual(new Headers(init.headers), new Headers({accept:'application/json'}));
    assert.equal(init.credentials, 'omit');
    assert.equal(init.redirect, 'error');
    assert.equal(init.method, 'GET');
    assert.ok(init.signal instanceof AbortSignal);
    return Response.json(result);
  }});
  assert.deepEqual(x, {count:1, tools:[{slug:'example-api',name:'Example API',source:'https://agentready-tools.com/tools/example-api'}]});
});

test('zero is successful, not an HTTP or response error', async () => {
  assert.deepEqual(await searchCatalog(good, {fetch: reply({count:0, tools:[]})}), {count:0, tools:[]});
});

test('rejects bad input and extra credential fields before dispatch', async () => {
  for (const invalid of [{query:' '},{query:'x'.repeat(301)},{...good,limit:0},{...good,limit:11},{...good,limit:1.5},{...good,token:'fixture'}]) {
    await assert.rejects(searchCatalog(invalid, {fetch: async () => assert.fail('dispatched')}), TypeError);
  }
});

test('distinguishes HTTP from transport without exposing upstream diagnostics', async () => {
  await assert.rejects(searchCatalog(good, {fetch: async () => new Response('fixture-secret', {status:503})}),
    e => e instanceof AgentReadySearchError && e.code==='http_error' && e.status===503 && !e.message.includes('fixture-secret'));
  await assert.rejects(searchCatalog(good, {fetch: async () => {throw Error('fixture-secret');}}),
    e => e.code==='request_failed' && !e.message.includes('fixture-secret'));
});

test('rejects malformed, inconsistent, oversized and unsafe data', async () => {
  for (const fetch of [
    async () => new Response('not json'),
    reply({count:0,tools:result.tools}),
    reply({count:1,tools:[{slug:'../unsafe',name:'Example'}]}),
    reply({count:0,tools:[],padding:'x'.repeat(150*1024)}),
    reply({count:2,tools:[...result.tools,...result.tools]}),
  ]) await assert.rejects(searchCatalog({...good,limit:1}, {fetch}), {code:'unexpected_response'});
});

test('honors pre-cancellation before dispatch', async () => {
  const c=new AbortController();
  c.abort('internal detail');
  await assert.rejects(searchCatalog(good,{signal:c.signal,fetch:async()=>assert.fail('dispatched')}), {code:'request_failed'});
});
