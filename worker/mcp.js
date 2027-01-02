/** Stateless read-only MCP server (Streamable HTTP) over the same D1 data as /api/v1. */

import { readBlob } from "./blobs.js";
import { readShardJson } from "./shards.js";

const PROTOCOL = "2025-03-26";
const LICENSE = {
  alerts: "Alert texts as published by RCB on gov.pl. Unofficial copy.",
  shelters: "Punkty schronienia w Polsce, Komenda Główna PSP, CC BY 4.0.",
};

const TOOLS = [
  {
    name: "get_current_alerts",
    description: "Current RCB alerts. Optional voivodeship or powiat filter. Never cached. Paginated.",
    inputSchema: {
      type: "object",
      properties: {
        voivodeship: { type: "string", description: "Voivodeship id, e.g. mazowieckie" },
        powiat: { type: "string", description: "Powiat id, e.g. mazowieckie/warszawa" },
        limit: { type: "integer", minimum: 1, maximum: 50, default: 20 },
        cursor: { type: "integer", minimum: 0, default: 0 },
      },
    },
  },
  {
    name: "get_alert_history",
    description: "Archived RCB alerts in a date range, optional region filter. Paginated.",
    inputSchema: {
      type: "object",
      properties: {
        from: { type: "string", description: "Start date YYYY-MM-DD" },
        to: { type: "string", description: "End date YYYY-MM-DD" },
        region: { type: "string", description: "Voivodeship or powiat id" },
        limit: { type: "integer", minimum: 1, maximum: 50, default: 20 },
        cursor: { type: "integer", minimum: 0, default: 0 },
      },
    },
  },
  {
    name: "get_incursions",
    description: "Confirmed missile and drone cases in Polish airspace. Never cached.",
    inputSchema: {
      type: "object",
      properties: {
        limit: { type: "integer", minimum: 1, maximum: 20, default: 10 },
        cursor: { type: "integer", minimum: 0, default: 0 },
      },
    },
  },
  {
    name: "find_shelters",
    description: "Shelter points near lat/lon, or in a city and optional street. Limit at most 20.",
    inputSchema: {
      type: "object",
      properties: {
        lat: { type: "number" },
        lon: { type: "number" },
        city: { type: "string", description: "Place slug, e.g. warszawa" },
        street: { type: "string", description: "Street slug, e.g. ul-marszalkowska" },
        limit: { type: "integer", minimum: 1, maximum: 20, default: 10 },
      },
    },
  },
  {
    name: "get_region_info",
    description: "Shelter counts and names for one voivodeship.",
    inputSchema: {
      type: "object",
      properties: { voivodeship: { type: "string" } },
      required: ["voivodeship"],
    },
  },
  {
    name: "get_data_freshness",
    description: "When alert data and shelter data were last updated. Never cached.",
    inputSchema: { type: "object", properties: {} },
  },
];

function jsonRpc(id, result) {
  return { jsonrpc: "2.0", id, result };
}

function jsonRpcError(id, code, message) {
  return { jsonrpc: "2.0", id, error: { code, message } };
}

function textResult(obj) {
  return { content: [{ type: "text", text: JSON.stringify(obj) }], structuredContent: obj };
}

async function blob(db, key) {
  const body = await readBlob(db, key);
  return body ? JSON.parse(body) : null;
}

function page(items, cursor, limit) {
  const start = Math.max(0, cursor | 0);
  const size = Math.min(50, Math.max(1, limit || 20));
  const slice = items.slice(start, start + size);
  return { items: slice, next_cursor: start + size < items.length ? start + size : null, total: items.length };
}

function slimAlert(a) {
  return {
    id: a.id, title: a.title, date: a.date, category: a.category, status: a.status,
    voivodeships: a.voivodeships || a.regions?.voivodeships || [],
    powiaty: a.powiaty || a.regions?.powiaty || [],
    url: a.url,
  };
}

async function callTool(db, name, args, env) {
  args = args || {};
  if (name === "get_current_alerts") {
    const data = await blob(db, "alerts.json") || { alerts: [] };
    let rows = data.alerts || [];
    if (args.voivodeship) {
      rows = rows.filter((a) => (a.regions?.voivodeships || a.voivodeships || []).includes(args.voivodeship)
        || a.regions?.whole?.length);
    }
    if (args.powiat) {
      rows = rows.filter((a) => (a.regions?.powiaty || a.powiaty || []).includes(args.powiat));
    }
    const p = page(rows.map(slimAlert), args.cursor, args.limit);
    return { license: LICENSE.alerts, cache: "no-store", ...p, alerts: p.items };
  }
  if (name === "get_alert_history") {
    let sql = "SELECT payload FROM alerts WHERE 1=1";
    const bind = [];
    if (args.from) { sql += " AND date >= ?"; bind.push(args.from); }
    if (args.to) { sql += " AND date <= ?"; bind.push(args.to); }
    sql += " ORDER BY date DESC, id LIMIT 400";
    const { results } = await db.prepare(sql).bind(...bind).all();
    let rows = (results || []).map((r) => JSON.parse(r.payload));
    if (args.region) {
      rows = rows.filter((a) => (a.voivodeships || []).includes(args.region)
        || (a.powiaty || []).includes(args.region) || (Array.isArray(a.whole) ? a.whole.length : a.whole));
    }
    const p = page(rows.map(slimAlert), args.cursor, args.limit);
    return { license: LICENSE.alerts, ...p, alerts: p.items };
  }
  if (name === "get_incursions") {
    const data = await blob(db, "incursions.json") || { events: [] };
    const events = (data.events || []).map((e) => ({
      id: e.id, date: e.date, title_pl: e.title_pl, summary_pl: e.summary_pl,
    }));
    const p = page(events, args.cursor, Math.min(20, args.limit || 10));
    return { license: LICENSE.alerts, cache: "no-store", ...p, events: p.items };
  }
  if (name === "find_shelters") {
    const limit = Math.min(20, Math.max(1, args.limit || 10));
    if (args.city) {
      const city = String(args.city).toLowerCase();
      const street = args.street ? String(args.street).toLowerCase() : "";
      let rows = [];
      if (street) {
        const row = await readShardJson(env, "street/" + city + "/" + street + ".json");
        rows = row ? row.points : [];
      } else {
        const row = await readShardJson(env, "city/" + city + ".json");
        if (row && row.points && row.points.length) rows = row.points;
        else if (row && row.points_chunks) {
          for (let i = 0; i < Math.min(row.points_chunks, 8); i++) {
            const chunk = await readShardJson(env, "city/" + city + "/points/" + i + ".json");
            if (chunk) rows.push(...chunk);
          }
        }
      }
      const points = rows.slice(0, limit).map((r) => ({
        id: r.id, url: r.url, addr: r.addr, lat: r.lat, lon: r.lon, access: r.access,
      }));
      return { license: LICENSE.shelters, attribution: LICENSE.shelters, count: points.length, points };
    }
    const lat = Number(args.lat), lon = Number(args.lon);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      return { error: "provide city, or lat and lon", license: LICENSE.shelters };
    }
    const cell = 0.05;
    const r0 = Math.floor(lat / cell), c0 = Math.floor(lon / cell);
    const found = [];
    for (let ring = 0; ring <= 6; ring++) {
      for (let r = r0 - ring; r <= r0 + ring; r++) {
        for (let c = c0 - ring; c <= c0 + ring; c++) {
          if (ring && r !== r0 - ring && r !== r0 + ring && c !== c0 - ring && c !== c0 + ring) continue;
          const chunk = await readShardJson(env, "cell/" + r + "_" + c + ".json");
          if (Array.isArray(chunk)) found.push(...chunk);
          else if (chunk && chunk.parts) {
            for (let i = 0; i < chunk.parts; i++) {
              const part = await readShardJson(env, "cell/" + r + "_" + c + "/" + i + ".json");
              if (part) found.push(...part);
            }
          }
        }
      }
      if (found.length >= limit) break;
    }
    const points = found.map((r) => ({
      id: r.id, url: r.url, addr: r.addr, lat: r.lat, lon: r.lon, access: r.access,
      distance_m: Math.round(6371000 * Math.hypot((r.lat - lat) * Math.PI / 180,
        (r.lon - lon) * Math.PI / 180 * Math.cos(lat * Math.PI / 180))),
    })).sort((a, b) => a.distance_m - b.distance_m).slice(0, limit);
    return { license: LICENSE.shelters, attribution: LICENSE.shelters, count: points.length, points };
  }
  if (name === "get_region_info") {
    const slug = String(args.voivodeship || "");
    const p = await readShardJson(env, "woj/" + slug + ".json");
    if (!p) return { error: "unknown voivodeship", license: LICENSE.shelters };
    return {
      license: LICENSE.shelters, attribution: LICENSE.shelters,
      voivodeship: p.woj, slug: p.slug, shelters: p.n, places: p.places_n,
      largest: (p.places || []).slice(0, 10),
    };
  }
  if (name === "get_data_freshness") {
    const cached = await caches.default.match("https://alerty.klioba.com/data/meta.json");
    const meta = cached ? await cached.json() : (await blob(db, "meta.json") || {});
    const hub = await readShardJson(env, "index.json");
    return {
      cache: "no-store",
      alerts: { checked_at: meta.checked_at || null, count: meta.count ?? null, active: meta.active ?? null },
      shelters: { data_date: hub?.data_date || null, license: LICENSE.shelters },
      license: LICENSE.alerts,
    };
  }
  return { error: "unknown tool" };
}

export function mcpManifest(site) {
  return {
    $schema: "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
    name: "com.klioba.alerty/mcp",
    description: "Read-only RCB alerts, history, incursions and shelter points for Poland.",
    version: "1.0.0",
    remotes: [{ type: "streamable-http", url: site + "/mcp" }],
  };
}

export function serverCard(site) {
  return {
    $schema: "https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json",
    name: "com.klioba.alerty/mcp",
    title: "Alerty RCB",
    description: "Read-only alerts and shelters for Poland.",
    version: "1.0.0",
    remotes: [{ type: "streamable-http", url: site + "/mcp" }],
  };
}

export async function handleMcp(request, env) {
  const site = env.SITE || "https://alerty.klioba.com";
  const headers = {
    "access-control-allow-origin": "*",
    "access-control-allow-methods": "GET, POST, OPTIONS",
    "access-control-allow-headers": "Content-Type, Accept, MCP-Protocol-Version, Mcp-Method",
    "cache-control": "no-store",
  };
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers });
  if (request.method === "GET") {
    return new Response(JSON.stringify(serverCard(site)), {
      headers: { ...headers, "content-type": "application/mcp-server-card+json" },
    });
  }
  if (request.method !== "POST") return new Response("method not allowed", { status: 405, headers });

  let msg;
  try { msg = await request.json(); } catch { 
    return Response.json(jsonRpcError(null, -32700, "parse error"), { headers });
  }
  const { id, method, params } = msg || {};
  if (method === "notifications/initialized" || method === "notifications/cancelled") {
    return new Response(null, { status: 202, headers });
  }
  if (method === "initialize") {
    return Response.json(jsonRpc(id, {
      protocolVersion: PROTOCOL,
      capabilities: { tools: { listChanged: false } },
      serverInfo: { name: "alerty-klioba", version: "1.0.0" },
      instructions: "Read-only. Live alert tools are never cached. Shelter data is CC BY 4.0.",
    }), { headers: { ...headers, "content-type": "application/json" } });
  }
  if (method === "ping" || method === "server/discover") {
    return Response.json(jsonRpc(id, { protocolVersion: PROTOCOL, capabilities: { tools: {} } }), { headers });
  }
  if (method === "tools/list") {
    return Response.json(jsonRpc(id, { tools: TOOLS }), { headers });
  }
  if (method === "tools/call") {
    const name = params?.name;
    if (!TOOLS.some((t) => t.name === name)) {
      return Response.json(jsonRpcError(id, -32602, "unknown tool"), { headers });
    }
    const out = await callTool(env.DB, name, params?.arguments || {}, env);
    return Response.json(jsonRpc(id, textResult(out)), { headers });
  }
  return Response.json(jsonRpcError(id, -32601, "method not found"), { headers });
}
