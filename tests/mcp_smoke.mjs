/** MCP client smoke: list tools and call get_current_alerts. */
const base = process.argv[2] || "http://127.0.0.1:8787";

async function rpc(method, params) {
  const r = await fetch(base + "/mcp", {
    method: "POST",
    headers: {
      "content-type": "application/json",
      accept: "application/json, text/event-stream",
      "mcp-protocol-version": "2025-03-26",
    },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
  });
  if (!r.ok) throw new Error(method + " HTTP " + r.status);
  const cache = r.headers.get("cache-control") || "";
  if (!cache.includes("no-store")) throw new Error("MCP response was cacheable: " + cache);
  return r.json();
}

const init = await rpc("initialize", {
  protocolVersion: "2025-03-26",
  capabilities: {},
  clientInfo: { name: "alerty-smoke", version: "1.0.0" },
});
if (!init.result?.serverInfo?.name) throw new Error("initialize failed");

const listed = await rpc("tools/list", {});
const names = (listed.result?.tools || []).map((t) => t.name);
for (const need of ["get_current_alerts", "get_alert_history", "get_incursions", "find_shelters", "get_region_info", "get_data_freshness"]) {
  if (!names.includes(need)) throw new Error("missing tool " + need);
}

const called = await rpc("tools/call", { name: "get_current_alerts", arguments: { limit: 5 } });
const payload = called.result?.structuredContent || JSON.parse(called.result.content[0].text);
if (!Array.isArray(payload.alerts)) throw new Error("get_current_alerts returned no alerts array");
if (!payload.license) throw new Error("missing license");
console.log("mcp smoke ok", names.length, "tools", payload.alerts.length, "alerts");
