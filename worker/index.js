import { handleApi, liveBlob } from "./api.js";
import { blobHash, readBlob, sha256Hex, writeBlob } from "./blobs.js";
import { handleMcp, mcpManifest, serverCard } from "./mcp.js";
import { renderHistoria } from "./historia.js";
import { enqueue, handleNotify, hmacOk, retryJobs } from "./notify.js";
import {
  renderDistrict, renderHub, renderPlace, renderPoint, renderStreet, renderWoj,
} from "./schrony.js";
import { readShard, readShardJson } from "./shards.js";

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
  if (kind === "shelter") {
    return { "cache-control": "public, max-age=86400, stale-while-revalidate=86400" };
  }
  if (kind === "history") return { "cache-control": "public, max-age=120, s-maxage=3600" };
  return { "cache-control": "public, max-age=600, s-maxage=86400" };
}

const META_CACHE = "https://alerty.klioba.com/data/meta.json";
const META_D1_MS = 10 * 60 * 1000;

async function liveMetaText(env) {
  const hit = await caches.default.match(META_CACHE);
  if (hit) return hit.text();
  return readBlob(env.DB, "meta.json");
}

async function rememberMeta(text) {
  await caches.default.put(META_CACHE, new Response(text, {
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  }));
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

async function renderSchrony(env, path) {
  const clean = path.endsWith("/") || path.endsWith(".json") ? path : path + "/";
  if (clean === "/schrony/" || clean === "/schrony") {
    const hub = await readShardJson(env, "index.json");
    return hub ? renderHub(hub) : null;
  }
  const parts = clean.replace(/^\/|\/$/g, "").split("/");
  if (parts[0] !== "schrony") return null;
  if (parts.length === 3 && parts[2] === "points.json") {
    return readShard(env, "city/" + parts[1] + ".points.json");
  }
  if (parts.length === 4 && parts[3] === "points.json") {
    if (parts[2].startsWith("dzielnica-")) {
      const d = await readShardJson(env, "district/" + parts[1] + "/" + parts[2].slice("dzielnica-".length) + ".json");
      return d ? JSON.stringify(d.points_json) : null;
    }
    const s = await readShardJson(env, "street/" + parts[1] + "/" + parts[2] + ".json");
    return s ? JSON.stringify(s.points_json) : null;
  }
  if (parts.length === 2) {
    const wojHtml = await readShard(env, "html/woj/" + parts[1] + ".html");
    if (wojHtml) return wojHtml;
    const woj = await readShardJson(env, "woj/" + parts[1] + ".json");
    if (woj) return renderWoj(woj);
    const cityHtml = await readShard(env, "html/city/" + parts[1] + ".html");
    if (cityHtml) return cityHtml;
    const place = await readShardJson(env, "city/" + parts[1] + ".json");
    if (place) {
      if (!place.place_ok) return null;
      return renderPlace(place);
    }
    return null;
  }
  if (parts.length === 3 && parts[2].startsWith("dzielnica-")) {
    const slug = parts[2].slice("dzielnica-".length);
    const html = await readShard(env, "html/district/" + parts[1] + "/" + slug + ".html");
    if (html) return html;
    const row = await readShardJson(env, "district/" + parts[1] + "/" + slug + ".json");
    return row ? renderDistrict(row) : null;
  }
  if (parts.length === 3 && /^(ul|al|pl|os)-/.test(parts[2]) && !/-[0-9a-f]{8}$/.test(parts[2])) {
    const html = await readShard(env, "html/street/" + parts[1] + "/" + parts[2] + ".html");
    if (html) return html;
    const row = await readShardJson(env, "street/" + parts[1] + "/" + parts[2] + ".json");
    return row ? renderStreet(row) : null;
  }
  if (parts.length === 3) {
    const row = await readShardJson(env, "point/" + parts[1] + "/" + parts[2] + ".json");
    return row ? renderPoint(row) : null;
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
  };
  if (path === "/data/meta.json") {
    const body = await liveMetaText(env);
    if (body == null) return null;
    return new Response(body, { headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
    } });
  }
  if (map[path]) {
    const body = await liveBlob(env.DB, map[path]);
    if (body == null) return null;
    return new Response(body, { headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
    } });
  }
  if (path === "/data/shelters/index.json" || /^\/data\/shelters\/t\/[^/]+\.json$/.test(path)) {
    const asset = await env.ASSETS.fetch(new URL(path, "https://alerty.klioba.com"));
    if (asset.status === 404) return null;
    return new Response(asset.body, { headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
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
      let wrote = 0;
      if (body.alerts) {
        const text = typeof body.alerts === "string" ? body.alerts : JSON.stringify(body.alerts);
        const hash = body.alerts_hash || await sha256Hex(text);
        if (await blobHash(env.DB, "alerts.json") !== hash) {
          await writeBlob(env.DB, "alerts.json", text, hash);
          wrote += 1;
        }
      }
      if (body.meta) {
        const text = typeof body.meta === "string" ? body.meta : JSON.stringify(body.meta);
        await rememberMeta(text);
        const prev = await readBlob(env.DB, "meta.json");
        let stale;
        try {
          const prevAt = prev ? Date.parse(JSON.parse(prev).checked_at || "") : 0;
          stale = !prevAt || (Date.now() - prevAt) >= META_D1_MS;
        } catch {
          stale = true;
        }
        if (stale) {
          await writeBlob(env.DB, "meta.json", text, await sha256Hex(text));
          wrote += 1;
        }
      }
      if (body.archive) {
        const text = typeof body.archive === "string" ? body.archive : JSON.stringify(body.archive);
        const hash = await sha256Hex(text);
        if (await blobHash(env.DB, "archive.json") !== hash) {
          await writeBlob(env.DB, "archive.json", text, hash);
          wrote += 1;
        }
      }
      const events = body.events || [];
      for (const ev of events) {
        await enqueue(env, ev.alert, ev.kind || "new");
      }
      if (events.length) ctx.waitUntil(retryJobs(env));
      return new Response(JSON.stringify({ ok: true, queued: events.length, wrote }), {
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
      const html = await renderSchrony(env, lookup);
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
