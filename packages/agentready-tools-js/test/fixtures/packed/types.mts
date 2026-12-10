import {searchCatalog, AgentReadySearchError, type CatalogTool, type SearchResult} from '@agentready-tools/client';
const data: SearchResult = await searchCatalog({query:'example API'}, {fetch: globalThis.fetch});
const links: CatalogTool[] = data.tools;
const err = new AgentReadySearchError('request_failed','safe');
console.log(links, err.code);
