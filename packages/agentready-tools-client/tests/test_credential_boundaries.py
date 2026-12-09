import unittest
import httpx

from agentready_tools import AgentReady


class CredentialBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_vendor_and_catalog_credentials_do_not_cross(self):
        catalog_key = "ar_" + "a" * 32
        vendor_key = "fake-vendor-key-for-fixture-only"
        requests = []

        def send(req):
            requests.append((req.method, req.url.host, req.url.path))
            self.assertEqual(req.url.scheme, "https")
            self.assertNotIn(catalog_key, str(req.url))
            self.assertNotIn(vendor_key, str(req.url))
            self.assertNotIn("Authorization", req.headers)
            if req.url.host == "agentready-tools.com":
                self.assertEqual(req.headers["x-agentready-token"], catalog_key)
                self.assertNotIn("x-api-key", req.headers)
                return httpx.Response(200, json={"tools": [
                    {"slug": "exa", "name": "Exa", "url": "https://exa.ai"}
                ]})
            self.assertEqual(req.url.host, "api.exa.ai")
            self.assertEqual(req.headers["x-api-key"], vendor_key)
            self.assertNotIn("x-agentready-token", req.headers)
            return httpx.Response(200, json={"results": [
                {"title": "Metadata", "url": "https://example.org/metadata"}
            ]})

        async with AgentReady(token=catalog_key, transport=httpx.MockTransport(send)) as catalog:
            async with AgentReady.exa(api_key=vendor_key, transport=httpx.MockTransport(send)) as exa:
                self.assertEqual((await catalog.search("text search"))[0].slug, "exa")
                self.assertEqual((await exa.search("public packaging docs"))[0].title, "Metadata")
                self.assertEqual((await catalog.search("text search"))[0].slug, "exa")
        self.assertEqual(requests, [
            ("GET", "agentready-tools.com", "/api/search"),
            ("POST", "api.exa.ai", "/search"),
            ("GET", "agentready-tools.com", "/api/search"),
        ])
