import { test } from "node:test";
import assert from "node:assert/strict";
import { handleMcp, mcpManifest, serverCard } from "../worker/mcp.js";

function fakeDb(alerts) {
  return {
    prepare(sql) {
      return {
        bind() { return this; },
        async first() {
          if (sql.includes("meta")) return { value: "2026-01-01" };
          return null;
        },
        async all() {
          if (sql.includes("blobs")) {
            return { results: [{ body: JSON.stringify({ alerts, count: alerts.length, active: 0 }) }] };
          }
          return { results: [] };
        },
      };
    },
  };
}

test("MCP tools/list and get_current_alerts stay uncached and attributed", async () => {
  const env = { DB: fakeDb([{ id: "a1", title: "Test", date: "2026-01-01", status: "active" }]), SITE: "https://alerty.klioba.com" };
  const list = await handleMcp(new Request("https://alerty.klioba.com/mcp", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list", params: {} }),
  }), env);
  assert.equal(list.headers.get("cache-control"), "no-store");
  const listed = await list.json();
  assert.ok(listed.result.tools.some((t) => t.name === "get_current_alerts"));

  const call = await handleMcp(new Request("https://alerty.klioba.com/mcp", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/call", params: { name: "get_current_alerts", arguments: { limit: 5 } } }),
  }), env);
  const body = await call.json();
  assert.equal(body.result.structuredContent.alerts[0].id, "a1");
  assert.match(body.result.structuredContent.license, /RCB/);
});

test("MCP discovery documents name the streamable HTTP endpoint", () => {
  const site = "https://alerty.klioba.com";
  assert.equal(mcpManifest(site).remotes[0].url, site + "/mcp");
  assert.equal(serverCard(site).name, "com.klioba.alerty/mcp");
});
