import { readBlob } from "./blobs.js";
import { haversineM } from "./text.js";

const LICENSE = {
  alerts: "Alert texts as published by RCB on gov.pl. Unofficial copy.",
  shelters: "Punkty schronienia w Polsce, Komenda Główna PSP, CC BY 4.0.",
};

function json(data, { cache, status = 200 } = {}) {
  const headers = {
    "content-type": "application/json; charset=utf-8",
    "access-control-allow-origin": "*",
    "access-control-allow-methods": "GET, HEAD, OPTIONS",
    "cache-control": cache,
  };
  return new Response(JSON.stringify(data), { status, headers });
}

export function apiCache(live) {
  return live ? "no-store" : "public, max-age=300, s-maxage=86400";
}

export function openapi(site) {
  return {
    openapi: "3.1.0",
    info: {
      title: "Alerty RCB API",
      version: "1.0.0",
      description: "Read-only JSON for current RCB alerts, the archive, incursions and shelter points. A read-only MCP server is at /mcp.",
      license: { name: "CC BY 4.0 (shelter data)", url: "https://creativecommons.org/licenses/by/4.0/" },
    },
    servers: [{ url: site + "/api/v1" }],
    paths: {
      "/alerts": { get: { summary: "Current alerts (never cached)", responses: { 200: { description: "alerts.json shape" } } } },
      "/meta": { get: { summary: "Freshness of the current alert copy", responses: { 200: { description: "meta.json shape" } } } },
      "/archive": { get: { summary: "Archive with optional from, to, type, region filters", responses: { 200: { description: "archive rows" } } } },
      "/incursions": { get: { summary: "Confirmed airspace incursions", responses: { 200: { description: "incursions.json shape" } } } },
      "/shelters": { get: { summary: "Shelters by city and optional street", responses: { 200: { description: "points" } } } },
      "/shelters/nearest": { get: { summary: "Nearest shelters by lat/lon", responses: { 200: { description: "points with distance_m" } } } },
    },
  };
}

export function apiCatalog(site) {
  return {
    linkset: [
      {
        anchor: site + "/api/v1",
        "service-desc": [{ href: site + "/api/v1/openapi.json", type: "application/json" }],
        "service-doc": [{ href: site + "/llms.txt", type: "text/plain" }],
        "mcp": [{ href: site + "/mcp", type: "application/json" }],
      },
    ],
  };
}

async function blob(db, key) {
  return readBlob(db, key);
}

export async function handleApi(request, env, url) {
  const db = env.DB;
  const path = url.pathname.replace(/\/$/, "") || "/";
  if (request.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: {
      "access-control-allow-origin": "*",
      "access-control-allow-methods": "GET, HEAD, OPTIONS",
      "access-control-allow-headers": "Accept, Content-Type",
    } });
  }
  if (path === "/api/v1/openapi.json") {
    return json(openapi(env.SITE || "https://alerty.klioba.com"), { cache: apiCache(false) });
  }
  if (path === "/api/v1/alerts" || path === "/api/v1/alerts.json") {
    const raw = await blob(db, "alerts.json");
    const metaRaw = await blob(db, "meta.json");
    let payload = {};
    let meta = {};
    try { if (raw) payload = JSON.parse(raw); } catch { payload = {}; }
    try { if (metaRaw) meta = JSON.parse(metaRaw); } catch { meta = {}; }
    const alerts = Array.isArray(payload.alerts) ? payload.alerts : [];
    return json({
      source: payload.source || "https://www.gov.pl/web/rcb/komunikaty",
      parser: payload.parser,
      alerts,
      meta: {
        checked_at: meta.checked_at || null,
        count: meta.count ?? alerts.length,
        active: meta.active ?? alerts.filter((a) => a.status === "active").length,
        live: true,
      },
    }, { cache: "no-store" });
  }
  if (path === "/api/v1/meta") {
    const body = await blob(db, "meta.json");
    return new Response(body || "{}", { headers: {
      "content-type": "application/json; charset=utf-8",
      "access-control-allow-origin": "*",
      "cache-control": "no-store",
    } });
  }
  if (path === "/api/v1/incursions") {
    const body = await blob(db, "incursions.json");
    return new Response(body || "{}", { headers: {
      "content-type": "application/json; charset=utf-8",
      "access-control-allow-origin": "*",
      "cache-control": "no-store",
    } });
  }
  if (path === "/api/v1/archive") {
    const from = url.searchParams.get("from") || "";
    const to = url.searchParams.get("to") || "";
    const type = url.searchParams.get("type") || "";
    const region = url.searchParams.get("region") || "";
    let sql = "SELECT payload FROM alerts WHERE 1=1";
    const bind = [];
    if (from) { sql += " AND date >= ?"; bind.push(from); }
    if (to) { sql += " AND date <= ?"; bind.push(to); }
    if (type) { sql += " AND (ptype = ? OR category = ?)"; bind.push(type, type); }
    sql += " ORDER BY date, started_at, id";
    const { results } = await db.prepare(sql).bind(...bind).all();
    let alerts = results.map((r) => JSON.parse(r.payload));
    if (region) {
      alerts = alerts.filter((a) => a.whole || (a.voivodeships || []).includes(region)
        || (a.powiaty || []).some((p) => p === region || p.startsWith(region + "/")));
    }
    return json({
      source: "https://www.gov.pl/web/rcb/komunikaty",
      license: LICENSE.alerts,
      count: alerts.length,
      alerts,
    }, { cache: "no-store" });
  }
  if (path === "/api/v1/shelters") {
    const city = (url.searchParams.get("city") || "").toLowerCase();
    const street = (url.searchParams.get("street") || "").toLowerCase();
    if (!city) return json({ error: "city is required", license: LICENSE.shelters }, { cache: apiCache(false), status: 400 });
    let sql = "SELECT payload FROM points WHERE place_slug = ?";
    const bind = [city];
    if (street) { sql += " AND street_slug = ?"; bind.push(street); }
    sql += " ORDER BY addr, id LIMIT 5000";
    const { results } = await db.prepare(sql).bind(...bind).all();
    return json({
      license: LICENSE.shelters,
      attribution: "Komenda Główna Państwowej Straży Pożarnej, CC BY 4.0",
      city, street: street || null, count: results.length,
      points: results.map((r) => JSON.parse(r.payload)),
    }, { cache: apiCache(false) });
  }
  if (path === "/api/v1/shelters/nearest") {
    const lat = Number(url.searchParams.get("lat"));
    const lon = Number(url.searchParams.get("lon"));
    const limit = Math.min(50, Math.max(1, Number(url.searchParams.get("limit") || 10)));
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      return json({ error: "lat and lon are required" }, { cache: apiCache(false), status: 400 });
    }
    // ~0.15° box first (indexed lat/lon), then widen if needed.
    let deg = 0.15;
    let rows = [];
    while (deg <= 1.2 && rows.length < limit) {
      const { results } = await db.prepare(
        "SELECT payload, lat, lon FROM points WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
      ).bind(lat - deg, lat + deg, lon - deg, lon + deg).all();
      rows = results;
      deg *= 2;
    }
    const scored = rows.map((r) => {
      const p = JSON.parse(r.payload);
      return { ...p, distance_m: haversineM({ lat, lon }, { lat: r.lat, lon: r.lon }) };
    }).sort((a, b) => a.distance_m - b.distance_m || a.id.localeCompare(b.id)).slice(0, limit);
    return json({
      license: LICENSE.shelters,
      attribution: "Komenda Główna Państwowej Straży Pożarnej, CC BY 4.0",
      lat, lon, count: scored.length, points: scored,
    }, { cache: apiCache(false) });
  }
  return json({ error: "not found" }, { cache: "no-store", status: 404 });
}

export async function liveBlob(db, key) {
  return blob(db, key);
}
