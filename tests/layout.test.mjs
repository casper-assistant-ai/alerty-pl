// tests/layout.test.mjs — desktop and phone layout of the shelter map, a city page,
// a blog post and a history page. The hub used to drop the map into the 360px sidebar
// because the city-links row did not span the two-column grid.
import { spawn } from "node:child_process";
import { createReadStream, existsSync, mkdtempSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { extname, join, normalize } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";

const DOCS = fileURLToPath(new URL("../docs", import.meta.url));
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
  ".webmanifest": "application/manifest+json",
  ".txt": "text/plain; charset=utf-8",
  ".xml": "application/xml; charset=utf-8",
};
const RETIRED = /alerty-pl-cao\.polandcentral\.cloudapp\.azure\.com/;

function findChrome() {
  const hit = [process.env.CHROME, "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium", "/usr/bin/chromium-browser"].filter(Boolean).find((p) => existsSync(p));
  if (!hit) throw new Error("Chrome not found; set CHROME");
  return hit;
}

function serveDocs() {
  const server = createServer((req, res) => {
    const url = new URL(req.url || "/", "http://127.0.0.1");
    let rel = decodeURIComponent(url.pathname);
    if (rel.endsWith("/")) rel += "index.html";
    const file = normalize(join(DOCS, rel));
    if (!(file === DOCS || file.startsWith(DOCS + "/")) || !existsSync(file) || !statSync(file).isFile()) {
      res.writeHead(404);
      res.end("not found");
      return;
    }
    res.writeHead(200, { "content-type": TYPES[extname(file)] || "application/octet-stream" });
    createReadStream(file).pipe(res);
  });
  return new Promise((ok) => server.listen(0, "127.0.0.1", () => ok(server)));
}

class CDP {
  constructor(url) {
    this.id = 0;
    this.wait = new Map();
    this.handlers = [];
    this.sock = new WebSocket(url);
    this.ready = new Promise((ok, bad) => { this.sock.onopen = ok; this.sock.onerror = bad; });
    this.sock.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.id && this.wait.has(m.id)) {
        const { ok, bad } = this.wait.get(m.id);
        this.wait.delete(m.id);
        m.error ? bad(new Error(m.error.message)) : ok(m.result);
      } else if (m.method) this.handlers.forEach((h) => h(m));
    };
  }
  send(method, params = {}, sessionId) {
    const id = ++this.id;
    this.sock.send(JSON.stringify({ id, method, params, sessionId }));
    return new Promise((ok, bad) => this.wait.set(id, { ok, bad }));
  }
  on(h) { this.handlers.push(h); }
}

async function launchChrome() {
  const dir = mkdtempSync(join(tmpdir(), "layout-"));
  const proc = spawn(findChrome(), ["--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run",
    "--remote-debugging-port=0", `--user-data-dir=${dir}`, "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const wsUrl = await new Promise((ok, bad) => {
    let buf = "";
    const t = setTimeout(() => bad(new Error("Chrome did not start: " + buf.slice(-400))), 20000);
    proc.stderr.on("data", (d) => {
      buf += d;
      const m = buf.match(/DevTools listening on (ws:\/\/\S+)/);
      if (m) { clearTimeout(t); ok(m[1]); }
    });
  });
  const cdp = new CDP(wsUrl);
  await cdp.ready;
  return { proc, cdp };
}

function isRetiredNoise(text) {
  return RETIRED.test(text) || /EventSource/.test(text);
}

async function openPage(cdp, url, width, height) {
  const errors = [];
  const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
  const on = (m) => {
    if (m.sessionId && m.sessionId !== sessionId) return;
    if (m.method === "Runtime.exceptionThrown") {
      const t = m.params.exceptionDetails?.exception?.description || m.params.exceptionDetails?.text || "exception";
      if (!isRetiredNoise(t)) errors.push(t);
    }
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") {
      const t = (m.params.args || []).map((a) => a.value || a.description || "").join(" ");
      if (!isRetiredNoise(t)) errors.push(t);
    }
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error") {
      const t = `${m.params.entry.text} ${m.params.entry.url || ""}`;
      if (!isRetiredNoise(t)) errors.push(t);
    }
    if (m.method === "Network.loadingFailed") {
      const t = `${m.params.errorText} ${m.params.type || ""}`;
      // Leaflet drops tiles that leave the view while it fits the city bounds.
      if (m.params.canceled || /ERR_ABORTED/.test(t)) return;
      if (!isRetiredNoise(t) && m.params.type !== "EventSource") errors.push("request failed: " + t);
    }
  };
  cdp.on(on);
  await cdp.send("Page.enable", {}, sessionId);
  await cdp.send("Runtime.enable", {}, sessionId);
  await cdp.send("Log.enable", {}, sessionId);
  await cdp.send("Network.enable", {}, sessionId);
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width, height, deviceScaleFactor: 1, mobile: width < 500,
  }, sessionId);
  const loaded = new Promise((ok) => {
    const t = setTimeout(ok, 15000);
    const h = (m) => {
      if (m.method === "Page.loadEventFired" && (!m.sessionId || m.sessionId === sessionId)) {
        clearTimeout(t);
        ok();
      }
    };
    cdp.on(h);
  });
  await cdp.send("Page.navigate", { url }, sessionId);
  await loaded;
  return { sessionId, errors, targetId };
}

async function evaluate(cdp, sessionId, expression) {
  const { result, exceptionDetails } = await cdp.send("Runtime.evaluate", {
    expression, returnByValue: true, awaitPromise: true,
  }, sessionId);
  if (exceptionDetails) throw new Error(exceptionDetails.text || "evaluate failed");
  return result.value;
}

async function waitUntil(cdp, sessionId, expression, ms = 12000) {
  const start = Date.now();
  while (Date.now() - start < ms) {
    if (await evaluate(cdp, sessionId, expression)) return;
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error("timed out waiting for " + expression);
}

const MEASURE = `(() => {
  const main = document.querySelector("main");
  const mr = main.getBoundingClientRect();
  const box = (sel) => {
    const el = document.querySelector(sel);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { w: r.width, h: r.height };
  };
  return {
    mainW: mr.width,
    map: box("#map") || box("#mapa"),
    wrap: box(".map-wrap") || box("#mapa") || box(".map-ph"),
    body: box(".blog-body") || box(".seo-page") || box("main"),
    markers: document.querySelectorAll("#map .leaflet-interactive, #mapa .leaflet-interactive, .leaflet-marker-icon").length,
    painted: (() => {
      const canvas = document.querySelector("#map canvas, #mapa canvas");
      if (!canvas || !canvas.width) return 0;
      const ctx = canvas.getContext("2d");
      if (!ctx) return 0;
      const { data } = ctx.getImageData(0, 0, canvas.width, canvas.height);
      let n = 0;
      for (let i = 3; i < data.length; i += 16) if (data[i] > 20) n++;
      return n;
    })(),
  };
})()`;

const MARKERS_READY = `(() => {
  if (document.querySelectorAll("#mapa .leaflet-interactive, #map .leaflet-interactive").length > 0) return true;
  const canvas = document.querySelector("#map canvas");
  if (!canvas || !canvas.width) return false;
  const ctx = canvas.getContext("2d");
  if (!ctx) return false;
  const { data } = ctx.getImageData(0, 0, canvas.width, canvas.height);
  for (let i = 3; i < data.length; i += 16) if (data[i] > 20) return true;
  return false;
})()`;

test("shelter, blog and history pages keep a usable content width", { timeout: 120000 }, async () => {
  const server = await serveDocs();
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}/`;
  const { proc, cdp } = await launchChrome();
  try {
    const cases = [
      { path: "schrony.html", w: 1280, h: 900, map: true },
      { path: "schrony.html", w: 390, h: 844, map: true },
      { path: "schrony/warszawa/", w: 1280, h: 900, map: true },
      { path: "schrony/warszawa/", w: 390, h: 844, map: true },
      { path: "en/schrony.html", w: 1280, h: 900, map: true },
      { path: "blog/alert-rcb-smog/", w: 1280, h: 900, content: true },
      { path: "historia/smog/", w: 1280, h: 900, content: true },
      { path: "", w: 1280, h: 900, home: true },
      { path: "en/", w: 1280, h: 900, home: true },
      { path: "uk/", w: 1280, h: 900, home: true },
    ];
    for (const c of cases) {
      const page = await openPage(cdp, base + c.path, c.w, c.h);
      if (c.map) {
        await waitUntil(cdp, page.sessionId, MARKERS_READY);
      } else {
        await waitUntil(cdp, page.sessionId, `!!document.querySelector("main h1")`);
      }
      const m = await evaluate(cdp, page.sessionId, MEASURE);
      const label = `${c.path || "index"} @ ${c.w}px`;
      assert.equal(page.errors.length, 0, `${label} console errors: ${page.errors.join(" | ")}`);
      if (c.map) {
        assert.ok(m.markers > 0 || m.painted > 20, `${label}: shelter markers did not render`);
        assert.ok(m.map && m.map.w >= 240, `${label}: map is ${m.map ? Math.round(m.map.w) : 0}px wide`);
        if (c.w >= 1280) {
          assert.ok(m.map.w >= m.mainW * 0.6,
            `${label}: map ${Math.round(m.map.w)}px is under 60% of content ${Math.round(m.mainW)}px`);
        } else {
          assert.ok(m.map.w >= c.w * 0.6,
            `${label}: map ${Math.round(m.map.w)}px is under 60% of the ${c.w}px screen`);
        }
      }
      if (c.content) {
        const width = m.body.w;
        if (c.path.startsWith("blog/")) {
          assert.ok(width >= 280, `${label}: article body ${Math.round(width)}px is too narrow`);
        } else {
          assert.ok(width >= m.mainW * 0.6 || width >= 600,
            `${label}: content ${Math.round(width)}px is under 60% of ${Math.round(m.mainW)}px and under 600px`);
        }
      }
      if (c.home) {
        assert.ok(m.map.w >= m.mainW * 0.5, `${label}: home map ${Math.round(m.map.w)}px`);
        assert.ok(m.wrap.w > 360, `${label}: home map wrap stayed in the sidebar`);
        const freshness = await evaluate(cdp, page.sessionId, `(() => {
          const time = document.querySelector("time[data-freshness]");
          return {
            warning: !!document.querySelector(".data-asof-stale"),
            staleText: /Jeśli ta data jest stara|If this time is old|Якщо ця дата давня/.test(document.body.innerText),
            datetime: time ? time.getAttribute("datetime") : "",
            shown: time ? time.textContent.trim() : "",
          };
        })()`);
        assert.equal(freshness.warning, false, `${label}: stale-data warning is still on the page`);
        assert.equal(freshness.staleText, false, `${label}: stale-data warning text is still visible`);
        assert.match(freshness.datetime, /^\d{4}-\d{2}-\d{2}T/, `${label}: datetime is ${freshness.datetime}`);
        assert.doesNotMatch(freshness.shown, /^\d{4}-\d{2}-\d{2}T/, `${label}: visible time is still ISO (${freshness.shown})`);
        assert.match(freshness.shown, /\d{1,2} \S+ \d{4}, \d{2}:\d{2}/, `${label}: visible time is ${freshness.shown}`);
        const footer = await evaluate(cdp, page.sessionId, `(() => {
          const foot = document.querySelector("footer");
          const ver = document.querySelector("footer #ver");
          return {
            disclaimer: !!foot?.querySelector(".foot-lead"),
            freshness: foot?.querySelector(".foot-data")?.innerText || "",
            credits: foot?.querySelectorAll(".foot-credits p").length || 0,
            notify: !!foot?.querySelector('a[href*="powiadomienia.html"]'),
            osm: !!foot?.querySelector('a[href*="openstreetmap.org/copyright"]'),
            mono: ver ? getComputedStyle(ver).fontFamily : "",
            oldWall: /ostatnią zapisaną kopię|last saved copy|останню збережену копію|co 30 minut|every 30 minutes/.test(foot?.innerText || ""),
          };
        })()`);
        assert.equal(footer.disclaimer, true, `${label}: footer disclaimer missing`);
        assert.match(footer.freshness, /5 minut|5 minutes|5 хвилин/, `${label}: footer freshness is ${footer.freshness}`);
        assert.ok(footer.credits >= 6, `${label}: footer credits ${footer.credits}`);
        assert.equal(footer.notify, true, `${label}: footer notifications link missing`);
        assert.equal(footer.osm, true, `${label}: OSM attribution missing`);
        assert.equal(footer.oldWall, false, `${label}: old footer wording is still present`);
        assert.doesNotMatch(footer.mono, /mono|plex mono/i, `${label}: version still uses monospace (${footer.mono})`);
      }
      await cdp.send("Target.closeTarget", { targetId: page.targetId });
    }
  } finally {
    proc.kill("SIGKILL");
    server.close();
  }
});

const BLOG_ALIGN = `(() => {
  const article = document.querySelector("article.blog-article");
  const head = document.querySelector(".blog-head");
  const h1 = document.querySelector(".blog-article h1");
  const back = document.querySelector(".blog-back");
  const h2 = document.querySelector(".blog-body h2");
  const p = document.querySelector(".blog-body p");
  const box = (el) => {
    const r = el.getBoundingClientRect();
    return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, w: r.width };
  };
  return {
    article: article && box(article),
    head: head && box(head),
    h1: h1 && box(h1),
    back: back && box(back),
    h2: h2 && box(h2),
    p: p && box(p),
    scrollW: document.documentElement.scrollWidth,
    clientW: document.documentElement.clientWidth,
  };
})()`;

test("blog article h2 and p share a left edge and the header sits in the column", { timeout: 60000 }, async () => {
  const server = await serveDocs();
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}/`;
  const { proc, cdp } = await launchChrome();
  try {
    for (const c of [
      { path: "blog/alert-rcb-smog/", w: 1280, h: 900 },
      { path: "blog/alert-rcb-smog/", w: 390, h: 844 },
      { path: "blog/co-to-jest-alert-rcb/", w: 1280, h: 900 },
    ]) {
      const page = await openPage(cdp, base + c.path, c.w, c.h);
      await waitUntil(cdp, page.sessionId, `!!document.querySelector(".blog-body h2")`);
      const m = await evaluate(cdp, page.sessionId, BLOG_ALIGN);
      const label = `${c.path} @ ${c.w}px`;
      assert.equal(page.errors.length, 0, `${label} console errors: ${page.errors.join(" | ")}`);
      assert.ok(m.article && m.head && m.h1 && m.h2 && m.p, `${label}: missing article pieces`);
      assert.ok(Math.abs(m.h2.left - m.p.left) <= 1,
        `${label}: h2 left ${m.h2.left.toFixed(1)} != p left ${m.p.left.toFixed(1)}`);
      assert.ok(Math.abs(m.h1.left - m.p.left) <= 1,
        `${label}: h1 left ${m.h1.left.toFixed(1)} != p left ${m.p.left.toFixed(1)}`);
      assert.ok(m.head.left >= m.article.left - 1 && m.head.right <= m.article.right + 1,
        `${label}: header sits outside the article card`);
      assert.ok(m.h1.left >= m.article.left - 1 && m.p.right <= m.article.right + 1,
        `${label}: header or body sits outside the content column`);
      assert.ok(m.back.left >= m.article.left - 1, `${label}: back link sits outside the card`);
      assert.ok(m.scrollW <= m.clientW + 1, `${label}: horizontal scroll ${m.scrollW} > ${m.clientW}`);
      if (c.w >= 1280) {
        assert.ok(m.article.w <= 820, `${label}: article card ${Math.round(m.article.w)}px is wider than the reading column`);
      }
      await cdp.send("Target.closeTarget", { targetId: page.targetId });
    }
  } finally {
    proc.kill("SIGKILL");
    server.close();
  }
});
