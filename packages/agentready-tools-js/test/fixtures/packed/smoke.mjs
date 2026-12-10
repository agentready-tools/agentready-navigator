import assert from 'node:assert/strict';
import {searchCatalog, AgentReadySearchError} from '@agentready-tools/client';
const input={query:'send an SMS'};
const fetch = async (url, init) => {
  assert.equal(url.href, 'https://agentready-tools.com/api/search?q=send+an+SMS&limit=5');
  assert.deepEqual({method:init.method, credentials:init.credentials, redirect:init.redirect}, {method:'GET',credentials:'omit',redirect:'error'});
  return Response.json({count:1, tools:[{slug:'example-api',name:'Example API'}]});
};
assert.equal((await searchCatalog(input,{fetch})).tools[0].source, 'https://agentready-tools.com/tools/example-api');
assert.deepEqual(await searchCatalog(input,{fetch:async()=>Response.json({count:0,tools:[]})}),{count:0,tools:[]});
await assert.rejects(searchCatalog(input,{fetch:async()=>new Response('fake',{status:503})}), e => e instanceof AgentReadySearchError && e.code==='http_error' && e.status===503);
console.log('Installed archive ESM runtime: success, zero, error passed');
