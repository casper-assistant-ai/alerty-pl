import { handleApi, liveBlob } from "./api.js";
import { readBlob, writeBlob } from "./blobs.js";
import { handleMcp, mcpManifest, serverCard } from "./mcp.js";
import { renderHistoria } from "./historia.js";
import { enqueue, handleNotify, hmacOk, retryJobs } from "./notify.js";
import {
  renderDistrict, renderHub, renderPlace, renderPoint, renderStreet, renderWoj,
} from "./schrony.js";

const LIVE_HOME = new Set([
  "/", "/index.html", "/index.md",
  "/en/", "/en/index.html", "/en/index.md",
  "/uk/", "/uk/index.html", "/uk/index.md",
]);

const LIVE_PREFIX = ["/data/alerts.json", "/data/meta.json", "/data/archive.json",
  "/data/unmatched.json", "/events/"];

const LINK_HOME =
  '<https://alerty.klioba.com/llms.txt>; rel="describedby"; type="text/markdown", ' +
  '<https://alerty.klioba.com/index.md>; rel="alternate"; type="text/markdown"';

const BOT = /bot|crawl|spider|slurp|bingpreview|facebookexternalhit|ia_archiver/i;
const bursts = new Map();

function isLivePath(path) {
  if (LIVE_HOME.has(path)) return true;
  if (path === "/mcp" || path.startsWith("/mcp/")) return true;
  if (path.startsWith("/api/v1/alerts") || path === "/api/v1/meta" || path === "/api/v1/incursions"
      || path.startsWith("/api/v1/archive")) return true;
  return LIVE_PREFIX.some((p) => path === p || path.startsWith(p));
}

function cacheable(path) {
  if (isLivePath(path)) return false;
  if (path.startsWith("/schrony")) return true;
  if (path.startsWith("/historia/") || path.startsWith("/historia")) return true;
  if (path.startsWith("/blog")) return true;
  if (path.startsWith("/api/v1/shelters") || path === "/api/v1/openapi.json") return true;
  return true; // static assets
}

function cachedHeaders(kind) {
  if (kind === "shelter") return { "cache-control": "public, max-age=300, s-maxage=86400" };
  if (kind === "history") return { "cache-control": "public, max-age=120, s-maxage=3600" };
  return { "cache-control": "public, max-age=600, s-maxage=86400" };
}

function wantsMarkdown(request) {
  return (request.headers.get("accept") || "").includes("text/markdown");
}

function botGuard(request, path) {
  if (!path.startsWith("/schrony") && path !== "/mcp" && path !== "/mcp/") return null;
  const ua = request.headers.get("user-agent") || "";
  if (!BOT.test(ua)) return null;
  if (/googlebot|bingbot|duckduckbot/i.test(ua)) return null;
  const ip = request.headers.get("cf-connecting-ip") || "local";
  const now = Date.now();
  const slot = bursts.get(ip) || { n: 0, t: now };
  if (now - slot.t > 60000) { slot.n = 0; slot.t = now; }
  slot.n += 1;
  bursts.set(ip, slot);
  if (slot.n > 60) {
    return new Response("Too many requests", { status: 429, headers: { "retry-after": "60", "cache-control": "no-store" } });
  }
  return null;
}

async function d1json(db, sql, ...bind) {
  const row = await db.prepare(sql).bind(...bind).first();
  return row;
}

async function renderSchrony(db, path) {
  const clean = path.endsWith("/") ? path : path + "/";
  if (clean === "/schrony/") {
    const row = await d1json(db, "SELECT value FROM meta WHERE key = ?", "schrony_hub");
    return row ? renderHub(JSON.parse(row.value)) : null;
  }
  const parts = clean.replace(/^\/|\/$/g, "").split("/");
  if (parts[0] !== "schrony") return null;
  if (parts.length === 2 && parts[1] === "urls.json") {
    return readBlob(db, "urls.json");
  }
  if (parts.length === 3 && parts[2] === "points.json") {
    return readBlob(db, "points:" + parts[1]);
  }
  if (parts.length === 4 && parts[3] === "points.json") {
    if (parts[2].startsWith("dzielnica-")) {
      const row = await d1json(db, "SELECT payload FROM districts WHERE place_slug = ? AND slug = ?",
        parts[1], parts[2].slice("dzielnica-".length));
      if (!row) return null;
      return JSON.stringify(JSON.parse(row.payload).points_json);
    }
    const row = await d1json(db, "SELECT payload FROM streets WHERE place_slug = ? AND slug = ?", parts[1], parts[2]);
    if (!row) return null;
    return JSON.stringify(JSON.parse(row.payload).points_json);
  }
  if (parts.length === 2) {
    const woj = await d1json(db, "SELECT payload FROM woj_hubs WHERE slug = ?", parts[1]);
    if (woj) return renderWoj(JSON.parse(woj.payload));
    const place = await d1json(db, "SELECT payload FROM places WHERE slug = ?", parts[1]);
    if (place) {
      const p = JSON.parse(place.payload);
      if (!p.place_ok) return null;
      return renderPlace(p);
    }
    return null;
  }
  if (parts.length === 3 && parts[2].startsWith("dzielnica-")) {
    const row = await d1json(db, "SELECT payload FROM districts WHERE place_slug = ? AND slug = ?",
      parts[1], parts[2].slice("dzielnica-".length));
    return row ? renderDistrict(JSON.parse(row.payload)) : null;
  }
  if (parts.length === 3 && /^(ul|al|pl|os)-/.test(parts[2]) && !/-[0-9a-f]{8}$/.test(parts[2])) {
    const row = await d1json(db, "SELECT payload FROM streets WHERE place_slug = ? AND slug = ?", parts[1], parts[2]);
    return row ? renderStreet(JSON.parse(row.payload)) : null;
  }
  if (parts.length === 3) {
    const url = `/schrony/${parts[1]}/${parts[2]}/`;
    const row = await d1json(db, "SELECT payload FROM points WHERE url = ?", url);
    return row ? renderPoint(JSON.parse(row.payload)) : null;
  }
  return null;
}

async function serveLiveData(env, path) {
  const map = {
    "/data/alerts.json": "alerts.json",
    "/data/meta.json": "meta.json",
    "/data/archive.json": "archive.json",
    "/data/unmatched.json": "unmatched.json",
    "/data/changelog.json": "changelog.json",
    "/events/incursions.json": "incursions.json",
    "/data/shelters/index.json": "shelters-index.json",
  };
  if (map[path]) {
    const body = await liveBlob(env.DB, map[path]);
    if (body == null) return null;
    const live = path !== "/data/changelog.json" && path !== "/data/shelters/index.json";
    return new Response(body, { headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": live ? "no-store" : "public, max-age=300, s-maxage=86400",
    } });
  }
  const cell = path.match(/^\/data\/shelters\/t\/([^/]+)\.json$/);
  if (cell) {
    const body = await readBlob(env.DB, "shelter:" + cell[1]);
    if (body == null) return null;
    return new Response(body, { headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "public, max-age=300, s-maxage=86400",
    } });
  }
  return null;
}

async function homepage(request, env, path) {
  const md = wantsMarkdown(request) && (path === "/" || path === "/index.html"
    || path === "/en/" || path === "/en/index.html" || path === "/uk/" || path === "/uk/index.html");
  let assetPath = path;
  if (md) {
    if (path.startsWith("/en")) assetPath = "/en/index.md";
    else if (path.startsWith("/uk")) assetPath = "/uk/index.md";
    else assetPath = "/index.md";
  } else if (path === "/") assetPath = "/index.html";
  else if (path === "/en/") assetPath = "/en/index.html";
  else if (path === "/uk/") assetPath = "/uk/index.html";
  const asset = await env.ASSETS.fetch(new URL(assetPath, request.url));
  const headers = new Headers(asset.headers);
  headers.set("cache-control", "no-store");
  headers.set("vary", "Accept");
  if (path === "/" || path === "/index.html" || path === "/index.md" || md) {
    headers.set("link", LINK_HOME);
  }
  if (md || assetPath.endsWith(".md")) headers.set("content-type", "text/markdown; charset=utf-8");
  return new Response(asset.body, { status: asset.status, headers });
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    let path = url.pathname;
    if (path.length > 1 && path.endsWith("/") && !path.startsWith("/schrony") && !path.startsWith("/historia")
        && path !== "/en/" && path !== "/uk/" && path !== "/blog/" && !path.startsWith("/blog/")
        && path !== "/en/blog/" && path !== "/uk/blog/") {
      // keep trailing slash for directory pages handled below
    }

    if (path === "/mcp" || path === "/mcp/") {
      const ip = request.headers.get("cf-connecting-ip") || "local";
      const now = Date.now();
      const slot = bursts.get("mcp:" + ip) || { n: 0, t: now };
      if (now - slot.t > 60000) { slot.n = 0; slot.t = now; }
      slot.n += 1;
      bursts.set("mcp:" + ip, slot);
      if (slot.n > 120) {
        return new Response("Too many requests", { status: 429, headers: { "retry-after": "60", "cache-control": "no-store" } });
      }
      return handleMcp(request, env);
    }
    if (path === "/mcp/server-card") {
      return new Response(JSON.stringify(serverCard(env.SITE || "https://alerty.klioba.com")), {
        headers: { "content-type": "application/mcp-server-card+json", "access-control-allow-origin": "*",
          "cache-control": "public, max-age=3600" },
      });
    }
    if (path === "/.well-known/mcp.json") {
      return new Response(JSON.stringify(mcpManifest(env.SITE || "https://alerty.klioba.com")), {
        headers: { "content-type": "application/json", "access-control-allow-origin": "*",
          "cache-control": "public, max-age=3600" },
      });
    }

    if (path === "/.well-known/api-catalog") {
      const { apiCatalog } = await import("./api.js");
      return new Response(JSON.stringify(apiCatalog(env.SITE || "https://alerty.klioba.com")), {
        headers: { "content-type": "application/linkset+json", "access-control-allow-origin": "*",
          "cache-control": "public, max-age=600" },
      });
    }

    if (path.startsWith("/api/v1/notify")) {
      return handleNotify(request, env, url);
    }

    if (path.startsWith("/api/v1")) {
      return handleApi(request, env, url);
    }

    if (path === "/internal/ingest" && request.method === "POST") {
      const raw = await request.text();
      const secret = env.INGEST_SECRET || "";
      const sig = request.headers.get("X-Alerty-Signature") || "";
      const bearer = (request.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
      const ok = (secret && bearer === secret) || await hmacOk(secret, raw, sig);
      if (!ok) return new Response("forbidden", { status: 403 });
      const body = JSON.parse(raw || "{}");
      if (body.alerts) {
        const text = typeof body.alerts === "string" ? body.alerts : JSON.stringify(body.alerts);
        await writeBlob(env.DB, "alerts.json", text);
      }
      if (body.meta) {
        const text = typeof body.meta === "string" ? body.meta : JSON.stringify(body.meta);
        await writeBlob(env.DB, "meta.json", text);
      }
      if (body.archive) {
        const text = typeof body.archive === "string" ? body.archive : JSON.stringify(body.archive);
        await writeBlob(env.DB, "archive.json", text);
      }
      const events = body.events || [];
      for (const ev of events) {
        await enqueue(env, ev.alert, ev.kind || "new");
      }
      if (events.length) ctx.waitUntil(retryJobs(env));
      return new Response(JSON.stringify({ ok: true, queued: events.length }), {
        headers: { "content-type": "application/json", "cache-control": "no-store" },
      });
    }

    const blocked = botGuard(request, path);
    if (blocked) return blocked;

    if (LIVE_HOME.has(path) || ((path === "/" || path === "/index.html") && wantsMarkdown(request))) {
      return homepage(request, env, path === "/index.html" ? "/" : path);
    }

    const live = await serveLiveData(env, path);
    if (live) return live;

    const cache = caches.default;
    const cacheKey = new Request(url.toString(), { method: "GET" });
    if (request.method === "GET" && cacheable(path) && !isLivePath(path)) {
      const hit = await cache.match(cacheKey);
      if (hit) return hit;
    }

    if (path.startsWith("/schrony")) {
      const lookup = path.endsWith(".json") ? path : (path.endsWith("/") ? path : path + "/");
      const html = await renderSchrony(env.DB, lookup);
      if (html == null) {
        const missing = await env.ASSETS.fetch(new URL("/404.html", request.url));
        return new Response(missing.body, { status: 404, headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } });
      }
      const isJson = lookup.endsWith(".json");
      const res = new Response(html, { headers: {
        "content-type": isJson ? "application/json; charset=utf-8" : "text/html; charset=utf-8",
        ...cachedHeaders("shelter"),
      } });
      if (request.method === "GET") ctx.waitUntil(cache.put(cacheKey, res.clone()));
      return res;
    }

    if (path.startsWith("/historia/") || path === "/historia") {
      const lookup = path.endsWith("/") ? path : path + "/";
      const { results } = await env.DB.prepare(
        "SELECT date, ptype, voivodeships, powiaty, whole, payload FROM alerts",
      ).all();
      const html = renderHistoria(lookup, results);
      if (!html) {
        const missing = await env.ASSETS.fetch(new URL("/404.html", request.url));
        return new Response(missing.body, { status: 404, headers: { "content-type": "text/html; charset=utf-8" } });
      }
      const res = new Response(html, { headers: {
        "content-type": "text/html; charset=utf-8",
        ...cachedHeaders("history"),
      } });
      if (request.method === "GET") ctx.waitUntil(cache.put(cacheKey, res.clone()));
      return res;
    }

    const asset = await env.ASSETS.fetch(request);
    if (asset.status !== 404) {
      const headers = new Headers(asset.headers);
      if (isLivePath(path)) headers.set("cache-control", "no-store");
      else headers.set("cache-control", headers.get("cache-control") || "public, max-age=600, s-maxage=86400");
      return new Response(asset.body, { status: asset.status, headers });
    }
    return asset;
  },

  async scheduled(_event, env, ctx) {
    ctx.waitUntil((async () => {
      await retryJobs(env);
      // Optional direct poll: only if gov.pl answers from Cloudflare egress.
      if (env.WORKER_POLL_GOV === "1") {
        try {
          const r = await fetch("https://www.gov.pl/web/rcb/komunikaty", { signal: AbortSignal.timeout(8000) });
          await env.DB.prepare("INSERT OR REPLACE INTO meta VALUES (?,?)")
            .bind("gov_probe", JSON.stringify({ ok: r.ok, status: r.status, at: new Date().toISOString() })).run();
        } catch (e) {
          await env.DB.prepare("INSERT OR REPLACE INTO meta VALUES (?,?)")
            .bind("gov_probe", JSON.stringify({ ok: false, error: String(e), at: new Date().toISOString() })).run();
        }
      }
    })());
  },
};
