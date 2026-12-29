// tests/site_check.test.mjs — the page checks of scripts/site_check.mjs are template literals that
// run in the browser, so a regex inside one writes its backslashes twice: \. alone is eaten by the
// template and \? becomes a quantifier, which made the hourly site check report a missing
// «Porównaj daty» link on a page that had it (#61). The live notification service's failed requests
// are judged apart from the tile servers (#70), and GIBS's empty tile, a 404 with an image, is not a
// failed request (#94).
import { existsSync, mkdtempSync, readdirSync, readFileSync } from "node:fs";
import { EventEmitter } from "node:events";
import { createServer } from "node:net";
import { createServer as createHttpServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import assert from "node:assert/strict";
import { BROWSER_TRANSIENT, LIVE, LIST_PENDING, LIST_WAIT, PAGES, PROBE_WAIT, SETTLE, START_TRIES, START_WAIT, STRIP_WAIT, devtools, isBrowserTransient, judge, liveLine, ownOrigins, probe, probeProblem, probeWord, settle, started } from "../scripts/site_check.mjs";

const src = readFileSync(new URL("../scripts/site_check.mjs", import.meta.url), "utf8");

// COMMON, MARKUP and every page's check, as the source spells them between the backticks
const templates = [...src.matchAll(/(?:const (COMMON|MARKUP) = |check: )`((?:[^`\\]|\\.)*)`/g)].map((m) => {
  const names = [...src.slice(0, m.index).matchAll(/name: "([^"]*)"/g)];
  return { name: m[1] || names[names.length - 1][1], raw: m[2] };
});
// the string the browser receives: the template literal evaluated
const inPage = (t) => new Function("return (`" + t.raw + "`)")();
// one check run against a stub page: querySelectorAll answers from the map of lists, querySelector from the map
// of elements or else the first of the selector's list (as in a page; a selector in neither is missing), location
// is the address
const run = (code, els, search, lists = {}) => {
  globalThis.document = { querySelector: (s) => els[s] ?? lists[s]?.[0] ?? null, querySelectorAll: (s) => lists[s] ?? [] };
  globalThis.location = { search };
  return new Function("return (" + code + ")")();
};

test("COMMON, MARKUP and every page check are read from the script", () => {
  assert.equal(templates.length, (src.match(/check: `/g) || []).length + 2);
  for (const t of templates) assert.ok(t.name && t.raw.includes("(() =>"), t.name);
});

test("a regex in a page template writes its backslashes twice, so the browser keeps them", () => {
  // in a template literal \. is just "." and \? is just "?", which in a regex quantifies the
  // letter before it: /porownaj.html?srodek=/ can never match a real link
  for (const t of templates) {
    assert.doesNotMatch(t.raw, /(?<!\\)\\(?!\\)/,
      `${t.name}: a lone backslash in the template is dropped; write two to get one in the page`);
  }
});

test("every check compiles as the browser reads it", () => {
  for (const t of templates) assert.doesNotThrow(() => new Function("return (" + inPage(t) + ")"), t.name);
});

test("the «Porównaj daty» check passes on the link the map page builds, and still catches a missing one", () => {
  const t = templates.find((x) => x.name.startsWith("Mapa, link do miejsca"));
  assert.ok(t, "the page check of the link to a place and its picture is gone");
  const code = inPage(t);
  assert.ok(code.includes("/porownaj\\.html\\?srodek=/"), "the browser must receive the escapes of /porownaj\\.html\\?srodek=/");
  const search = "?podklad=esri&srodek=50.5650,17.9650&zoom=15&zdjecie=2025-04-24";
  const els = {
    "#wayback option:checked": { textContent: "zdjęcie z 24.04.2025" },
    // what compareLink() in docs/app.js writes for this view
    "#compare": { href: "https://casper-assistant-ai.github.io/alerty-pl/porownaj.html?srodek=50.56500%2C17.96500&zoom=15&lewa=2025-03-27&prawa=2025-04-24" },
  };
  assert.deepEqual(run(code, els, search), []);
  assert.deepEqual(run(code, { ...els, "#compare": { href: "porownaj.html" } }, search), ["the «Porównaj daty» link is missing"]);
  assert.deepEqual(run(code, { ...els, "#compare": null }, search), ["the «Porównaj daty» link is missing"]);
});

// the fires view as a healthy page shows it (#94): the powiaty, true-colour tiles that loaded, <img>s in the fires
// pane of which some have loaded (Leaflet marks a tile that failed with no class), and #fires-note empty
const many = (n) => Array.from({ length: n }, () => ({}));
const FIRES_ELS = { "#day-label": { textContent: "15.08.2026" }, "#fires-note": { textContent: "" } };
const FIRES_LISTS = { ".leaflet-interactive": many(300), ".leaflet-tile-pane img.leaflet-tile-loaded": many(6),
  ".leaflet-fires-pane img": many(12), ".leaflet-fires-pane img.leaflet-tile-loaded": many(2) };
const firesCheck = (code, lists = {}, els = {}) => run(code, { ...FIRES_ELS, ...els }, "", { ...FIRES_LISTS, ...lists });
const NOTE = "Nie udało się pobrać pożarów z NASA GIBS za dzień 15.08.2026. Pokazane punkty mogą być niepełne.";
const NONE_LOADED = ["NASA FIRMS fire tiles did not load"];
const SOME_FAILED = ["NASA FIRMS: some fire tiles did not load, the page says: " + NOTE];

test("the fires check wants a fire tile that has loaded and an empty #fires-note, not just <img>s in the pane", () => {
  const t = templates.find((x) => x.name.startsWith("Mapa, NASA i pożary"));
  assert.ok(t, "the page check of the NASA view with the fires is gone");
  const code = inPage(t);
  assert.deepEqual(firesCheck(code), []);
  // #73: the <img>s are in the pane but not one of them loaded, a dead layer shown as nothing. The old check
  // (any .leaflet-fires-pane img) passed this; a pane without <img>s at all must fail the same way
  const unloaded = { ".leaflet-fires-pane img.leaflet-tile-loaded": [] };
  assert.deepEqual(firesCheck(code, unloaded), NONE_LOADED);
  assert.deepEqual(firesCheck(code, { ...unloaded, ".leaflet-fires-pane img": [] }), NONE_LOADED);
  // a tile failed while others loaded: fires() in docs/app.js says so in #fires-note, and the check passes it on
  assert.deepEqual(firesCheck(code, {}, { "#fires-note": { textContent: NOTE } }), SOME_FAILED);
  assert.deepEqual(firesCheck(code, unloaded, { "#fires-note": { textContent: NOTE } }), [...NONE_LOADED, ...SOME_FAILED]);
});

// a failed request as visit() records it
const fail = (kind, url, text = "net::ERR_FAILED") => ({ kind, detail: `${text} ${url}`, url });
const EVENTS = LIVE + "events";
const tile = (n) => `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/VIIRS_SNPP_CorrectedReflectance_TrueColor/default/2026-08-15/GoogleMapsCompatible_Level9/${n}/3/4.jpg`;

test("LIVE is the live service docs/common.js talks to", () => {
  const common = readFileSync(new URL("../docs/common.js", import.meta.url), "utf8");
  const api = common.match(/"(https:\/\/[^"]+\/alerty)"/)[1];
  assert.equal(LIVE, api + "/");
});

test("every page of docs/ is opened in Polish, English and Ukrainian", () => {
  // The Polish list PAGES had no entry for powiadomienia.html while LANG_PAGES had (EN and UK), so the notification
  // form was the one page the site check never judged in the site's own language (#271, the site-fixer's note of
  // 2026-11-30). A page added to docs/ from now on is missed here, not on the live site.
  const html = readdirSync(new URL("../docs/", import.meta.url)).filter((f) => f.endsWith(".html"));
  assert.ok(html.length >= 7, "docs/*.html reads short");
  for (const f of html) {
    const polish = f === "index.html" ? "" : f;
    const paths = PAGES.map((p) => p.path);
    assert.ok(paths.some((p) => p.split("?")[0] === polish), `${f} is not opened in Polish by the site check`);
    for (const code of ["en", "uk"]) {
      const opened = f === "404.html"
        ? paths.some((p) => p.startsWith("404.html") && p.includes("lang=" + code))
        : paths.some((p) => p.split("?")[0] === code + "/" + polish);
      assert.ok(opened, `${f} is not opened in ${code} by the site check`);
    }
  }
  for (const path of ["blog/", "blog/jak-korzystac-z-mapy-alertow/"]) {
    const paths = PAGES.map((p) => p.path);
    assert.ok(paths.some((p) => p.split("?")[0] === path && !/[?&]lang=/.test(p)), `${path} is not opened in Polish by the site check`);
    for (const code of ["en", "uk"]) {
      const opened = path === "blog/"
        ? paths.some((p) => p.split("?")[0] === code + "/blog/")
        : paths.some((p) => p.startsWith(path) && p.includes("lang=" + code));
      assert.ok(opened, `${path} is not opened in ${code} by the site check`);
    }
  }
});

test("the notifications check wants the voivodeships of #areas and the three channels", () => {
  // #areas is filled from VOIV (docs/notify.js) before the page asks the service, so the check holds while the
  // service is down; the channels are the page's own HTML
  const t = templates.find((x) => x.name === "Powiadomienia");
  assert.ok(t, "the page check of the notifications page is gone");
  const code = inPage(t);
  const full = { "#areas input[type=checkbox]": many(16), ".channels .card": many(3) };
  assert.deepEqual(run(code, {}, "", full), []);
  assert.deepEqual(run(code, {}, "", { ...full, "#areas input[type=checkbox]": [] }), ["notification form: fewer than 16 voivodeships to choose from"]);
  assert.deepEqual(run(code, {}, "", { ...full, "#areas input[type=checkbox]": many(15) }), ["notification form: fewer than 16 voivodeships to choose from"]);
  assert.deepEqual(run(code, {}, "", { ...full, ".channels .card": [] }), ["notification page: the three channels are missing"]);
});

test("every page view asks the live service as a first-time visitor: the check forgets what docs/common.js remembers, with the language", () => {
  // the views of a run share one profile; a service that gave nothing is remembered for ten minutes (#289), so a
  // key kept from view to view lets only the first view ask the service and the live line count 1 of 54 (#271)
  const common = readFileSync(new URL("../docs/common.js", import.meta.url), "utf8");
  const main = src.slice(src.indexOf("async function main("));
  const key = (name) => common.match(new RegExp(`\\b${name} = "([^"]+)"`))[1];
  for (const [name, what] of [["LANG_KEY", "the language a ?lang= visit chose"], ["DOWN_KEY", "a service that gave nothing"]]) {
    assert.ok(main.includes(`localStorage.removeItem("${key(name)}")`), `main() does not forget ${key(name)} (${what}) before a page view`);
  }
  assert.match(main, /Page\.addScriptToEvaluateOnNewDocument/); // before the page's own scripts run
});

test("the live service's failed requests are kept apart from the tiles", () => {
  // the NASA view of 15.08 while the service is down (#70): the stream's reconnects and a few tiles
  const p = [fail("network-3rd", EVENTS), ...Array.from({ length: 7 }, (_, i) => fail("http-3rd", tile(i), "404")),
    fail("network-3rd", EVENTS), fail("network-3rd", EVENTS)];
  const few = judge(p);
  assert.deepEqual(few.problems, [], "7 tiles stay under the limit of 8, whatever the stream does");
  assert.equal(few.live.length, 3);
  assert.equal(few.live[0].url, EVENTS);
  // 9 tiles are reported, by host, without the live service
  const many = judge([...p, fail("http-3rd", tile(8), "404"),
    fail("network-3rd", "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/1/2")]);
  assert.deepEqual(many.problems, [{ kind: "3rd-party",
    detail: `9 failed requests to other sites (8 × gibs.earthdata.nasa.gov, 1 × server.arcgisonline.com), e.g. 404 ${tile(0)}` }]);
  assert.equal(many.live.length, 3);
  // the 5xx of a proxy in front of the service is the service too; the site's own files are neither
  assert.equal(judge([fail("http-3rd", LIVE + "alerts", "502")]).live.length, 1);
  const own = judge([fail("network", "https://casper-assistant-ai.github.io/alerty-pl/data/alerts.json")]);
  assert.deepEqual(own.live, []);
  assert.equal(own.problems.length, 1);
});

// a tile GIBS has no data for: 404 whose body is a transparent image, which the map shows blank (#94)
const blank = (url) => ({ ...fail("http-3rd", url, "404"), mimeType: "image/png" });
const fire = (sat, n) => `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/VIIRS_${sat}_Thermal_Anomalies_375m_All/default/2026-08-15/GoogleMapsCompatible_Level9/7/${n}/33.png`;

test("GIBS's empty tile, a 404 with an image, is not a failed request; every other failure still counts", () => {
  // the fires view: three layers of 256 px tiles, a dozen empty ones each here
  const empty = ["SNPP", "NOAA20", "NOAA21"].flatMap((sat) => Array.from({ length: 12 }, (_, i) => blank(fire(sat, i))));
  assert.deepEqual(judge(empty), { problems: [], live: [] }, "36 empty tiles are not reported");
  // the 404s with another body among them are counted on their own: 9, not 45
  const html = Array.from({ length: 9 }, (_, i) => ({ ...fail("http-3rd", tile(i), "404"), mimeType: "text/html" }));
  assert.deepEqual(judge([...empty, ...html]).problems, [{ kind: "3rd-party",
    detail: `9 failed requests to other sites (9 × gibs.earthdata.nasa.gov), e.g. 404 ${tile(0)}` }]);
  // #73: GIBS answered every GetMap with a non-image, which the browser blocked; that is still 12 failed requests
  const wms = "https://gibs.earthdata.nasa.gov/wms/epsg3857/best/wms.cgi?service=WMS&request=GetMap&layers=VIIRS_SNPP_Thermal_Anomalies_375m_All";
  const blocked = Array.from({ length: 12 }, (_, i) => fail("network-3rd", `${wms}&i=${i}`, "net::ERR_BLOCKED_BY_ORB"));
  assert.deepEqual(judge([...empty, ...blocked]).problems, [{ kind: "3rd-party",
    detail: `12 failed requests to other sites (12 × gibs.earthdata.nasa.gov), e.g. ${blocked[0].detail}` }]);
  // a 404 with another body or without a known one, and any other status, an image or not: counted
  for (const [status, mimeType] of [["404", "text/html"], ["404", undefined], ["403", "image/png"], ["503", "image/png"]]) {
    const what = `${status} ${mimeType || "without a mimeType"}`;
    const nine = Array.from({ length: 9 }, (_, i) => ({ ...fail("http-3rd", tile(i), status), mimeType }));
    assert.equal(judge(nine).problems.length, 1, `${what}: 9 failed requests are reported`);
    assert.equal(judge(nine.slice(0, 8)).problems.length, 0, `${what}: 8 stay under the limit`);
  }
});

test("visit() keeps the response's mimeType on an HTTP error, which judge() needs to know an empty tile", () => {
  // without it judge() counts every empty tile again, and the hourly check reports the fires view on every run
  const received = src.slice(src.indexOf('case "Network.responseReceived"'), src.indexOf('case "Network.loadingFailed"'));
  assert.match(received, /mimeType: p\.response\.mimeType/);
});

test("one line for the run when the live service did not answer", () => {
  const view = (live) => ({ page: "Mapa", viewport: "desktop", problems: [], ...(live ? { live } : {}) });
  const views = [view([fail("network-3rd", EVENTS)]), view([fail("network-3rd", EVENTS)]), view(),
    view([fail("network-3rd", EVENTS, "net::ERR_TIMED_OUT")])];
  const line = liveLine(views);
  assert.equal(line.page, "Live notification service");
  assert.equal(line.url, LIVE);
  assert.equal(line.viewport, "-");
  // two failures: each on the views that saw it, not the first one on every view with a failure (#271)
  assert.deepEqual(line.problems, [{ kind: "live", detail: `${fail("network-3rd", EVENTS).detail} on 2 of 4 page views; ${fail("network-3rd", EVENTS, "net::ERR_TIMED_OUT").detail} on 1 of 4 page views; the pages fall back to the Pages copy of the data until it answers (server/, outside this repository)` }]);
  assert.equal(liveLine([view(), view()]), null);
});

test("the live line names every failure, each on the views that saw it", () => {
  // #271: since #289 the 54 views of a run share one profile that forgets the remembered silence of the service
  // nowhere, so /alerts is asked on the first view only; its one abort was hidden behind the four of /config
  // (powiadomienia.html in EN and UK, desktop and phone), and «/config on 5 of 54 page views» was read on the
  // issue as the service answering on /alerts again.
  const view = (live) => ({ page: "Mapa", viewport: "desktop", problems: [], ...(live ? { live } : {}) });
  const gaveUp = (path) => fail("network-3rd", LIVE + path, "net::ERR_ABORTED");
  const tail = "; the pages fall back to the Pages copy of the data until it answers (server/, outside this repository)";
  const views = [view([gaveUp("alerts")]), ...Array.from({ length: 49 }, () => view()), ...Array.from({ length: 4 }, () => view([gaveUp("config")]))];
  assert.equal(liveLine(views).problems[0].detail, `${gaveUp("config").detail} on 4 of 54 page views; ${gaveUp("alerts").detail} on 1 of 54 page views${tail}`);
  // one failure: the line as before; a view that saw it twice is one view of it
  const two = [view([gaveUp("alerts"), gaveUp("alerts")]), view()];
  assert.equal(liveLine(two).problems[0].detail, `${gaveUp("alerts").detail} on 1 of 2 page views${tail}`);
});

// #271: the pages give up on the service after 2.5 s and Chrome says no more than net::ERR_ABORTED, so the live
// line read the same for eight days whether the machine was gone or the app hung. The runner asks the host itself.
test("the runner's own ask of the service names, in words that stay the same from run to run, the part that is down", () => {
  const host = "alerty-pl-cao.polandcentral.cloudapp.azure.com", at = host + ":443", health = LIVE + "health";
  const connect = PROBE_WAIT.connect / 1000, answer = PROBE_WAIT.answer / 1000;
  assert.equal(probeWord({ unknown: "TypeError" }), `the runner could not ask ${at} at all (TypeError)`);
  assert.equal(probeWord({ dns: "ENOTFOUND" }), `${host} does not resolve from the runner (ENOTFOUND): the service's public address is gone`);
  assert.equal(probeWord({ tcp: "ECONNREFUSED" }), `the connection to ${at} is refused: the machine answers, and nothing listens there (the reverse proxy in front of the app)`);
  assert.equal(probeWord({ tcp: "ETIMEDOUT" }), `no TCP connection to ${at} within ${connect} s (ETIMEDOUT): the machine is off or unreachable, or a firewall drops the packets`);
  assert.equal(probeWord({ tls: "CERT_HAS_EXPIRED" }), `the TLS handshake with ${at} fails (CERT_HAS_EXPIRED): its certificate, or what sits in front of the app`);
  assert.equal(probeWord({ status: 502 }), `GET ${health} answers HTTP 502: the reverse proxy in front of the app is up, the app behind it is not`);
  assert.equal(probeWord({ status: 503 }), `GET ${health} answers HTTP 503: the reverse proxy in front of the app is up, the app behind it is not`);
  assert.equal(probeWord({ status: 404 }), `GET ${health} answers HTTP 404: an answer, but not the service's`);
  assert.equal(probeWord({ status: 200 }), `GET ${health} answers HTTP 200: the service answers the runner, so the pages' silence lies elsewhere`);
  assert.equal(probeWord({ status: 200, health: { ok: false, error: "FetchError" } }),
    `GET ${health} answers HTTP 200 (ok: false, poll_error: FetchError): the service answers the runner, so the pages' silence lies elsewhere`);
  assert.equal(probeWord({ abort: true }), `the connection holds and GET ${health} has no answer within ${answer} s: the app takes connections and answers nothing`);
  assert.equal(probeWord({ error: "ECONNRESET" }), `the connection holds and GET ${health} fails (ECONNRESET)`);
  // it is one more problem of the live line, and the line of a run carries it
  const problem = probeProblem({ abort: true });
  assert.equal(problem.kind, "live");
  assert.match(problem.detail, /^the runner asked the service itself, with longer waits: .+ \(server\/, outside this repository\)$/);
  assert.match(src, /if \(service\) \{\n\s*\/\/[^\n]*\n\s*service\.problems\.push\(probeProblem\(await probe\(\)/, "liveLine's result of a run does not get the finding");
});

test("probe() asks a host in steps: a port nobody listens on, one that takes the connection and answers nothing, a service that answers", async () => {
  const listen = (srv) => new Promise((r) => srv.listen(0, "127.0.0.1", r));
  const wait = { connect: 3000, tls: 3000, answer: 700 };
  const closed = createServer();
  await listen(closed);
  const shut = closed.address().port;
  await new Promise((r) => closed.close(r));
  assert.deepEqual(await probe(`http://127.0.0.1:${shut}/`, wait), { tcp: "ECONNREFUSED" });
  // the state of #271 from the runner's side, if the app hangs: the connection holds, GET /health has no answer
  const silent = createHttpServer((_q, _res) => { /* takes the request and answers nothing */ });
  await listen(silent);
  try {
    assert.deepEqual(await probe(`http://127.0.0.1:${silent.address().port}/`, wait), { abort: true });
  } finally {
    // the asker gave up, the server's end of that connection stays open: end it, or close() never calls back
    silent.closeAllConnections();
    await new Promise((r) => silent.close(r));
  }
  // a service that answers: the status and what /health says of itself, without the field that moves with every poll
  const up = createHttpServer((_q, res) => {
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify({ ok: true, checked_at: "2026-12-08T03:00:00+01:00", poll_error: null, listeners: 3 }));
  });
  await listen(up);
  try {
    assert.deepEqual(await probe(`http://127.0.0.1:${up.address().port}/`, wait), { status: 200, health: { ok: true, error: null } });
  } finally {
    await new Promise((r) => up.close(r));
  }
  // a name that resolves to nothing is told from a host that does not answer: in a sandbox the resolver may answer
  // EAI_AGAIN, on a runner ENOTFOUND; both are the name's step
  const none = await probe("http://no-such-host.invalid/", wait);
  assert.ok(none.dns === "ENOTFOUND" || none.dns === "EAI_AGAIN", JSON.stringify(none));
});

// #229: GitHub Pages answers the github.io address with a 301 to the site's domain, the pages load their data
// there, and the check took that host for a third party's: a 503 of data/shelters/index.json was dropped as one
// tile, and the report said «Ładowanie…» on 26 page views without one address of the site's own.
const GH = "https://casper-assistant-ai.github.io/alerty-pl/";
const SITE = "https://alerty.klioba.com/";

test("the site's own files are recognised on the domain GitHub Pages redirects to", () => {
  const site = ownOrigins(GH);
  assert.equal(site.isOwn(GH + "data/meta.json"), true);
  assert.equal(site.isOwn(SITE + "data/shelters/index.json"), false, "not before the redirect is seen");
  site.redirected(SITE + "schrony.html", GH + "schrony.html"); // Network.requestWillBeSent with redirectResponse
  assert.equal(site.isOwn(SITE + "data/shelters/index.json"), true);
  assert.equal(site.isOwn("https://alerty.klioba.com.evil.example/data/shelters/index.json"), false, "another host with the same prefix");
  assert.equal(site.isOwn("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/1/2/3"), false);
  site.redirected("https://gibs.earthdata.nasa.gov/wms.cgi?x=1", "https://gibs.earthdata.nasa.gov/wms.cgi");
  site.redirected("data:text/html,1", GH + "index.html");
  assert.equal(site.isOwn("https://gibs.earthdata.nasa.gov/wms.cgi?x=1"), false, "a redirect of another site makes nothing the site's own");
  assert.equal(site.isOwn("data:text/html,1"), false);
  // visit() files by it: a failed request of the site's own is an http or network problem on every count
  const v = src.slice(src.indexOf("async function visit("), src.indexOf("// The HTML of each page"));
  assert.match(v, /const site = ownOrigins\(BASE\)/);
  assert.match(v, /const own = site\.isOwn\(p\.response\.url\)/);
  assert.match(v, /kind: site\.isOwn\(url\) \? "network" : "network-3rd"/);
  assert.match(v, /if \(p\.redirectResponse\) site\.redirected\(p\.request\.url, p\.redirectResponse\.url\)/);
  assert.equal(judge([{ kind: "http", detail: "503 " + SITE + "data/shelters/index.json", url: SITE + "data/shelters/index.json" }]).problems.length, 1);
});

test("a request the page still waits for when its checks ran is named, and so is the live service the page gave up on", () => {
  // the map page waits on RCB.strip(), which waits on the live service: everything after it is «not drawn»
  const v = src.slice(src.indexOf("async function visit("), src.indexOf("// The HTML of each page"));
  const wired = (code) => assert.ok(v.includes(code), "visit() no longer has: " + code);
  wired('case "Network.loadingFinished": pending.delete(p.requestId);'); // a request that answered is not waited for
  wired('if (/^(Image|Font)$/.test(type) || /\\/events$/.test(url)) continue;'); // tiles, fonts and the stream: the page checks' business
  wired('kind: service ? "network-3rd" : "network", detail: `no answer while the page was checked ');
  // a hung /alerts fetch is aborted by docs/common.js after its wait: an abort the check used to drop with the rest
  wired('const gaveUp = url.startsWith(LIVE) && !/\\/events$/.test(url) && /ERR_ABORTED/.test(p.errorText);');
  wired('if (gaveUp || (!/ERR_ABORTED|ERR_BLOCKED_BY_CLIENT/.test(p.errorText) && !p.canceled))');
  wired('no answer before the page gave up on the service: ');
  // judged like the service's other failures: one line for the run, the site's own file on its page view
  const alerts = LIVE + "alerts";
  const waiting = { kind: "network-3rd", detail: "no answer while the page was checked " + alerts, url: alerts };
  const view = (live, problems = []) => ({ page: "Mapa", viewport: "desktop", problems, ...(live ? { live } : {}) });
  const line = liveLine([view([waiting]), view([waiting], [{ kind: "network", detail: "no answer while the page was checked " + SITE + "data/alerts.json" }]), view()]);
  assert.equal(line.problems[0].detail, `${waiting.detail} on 2 of 3 page views; the pages fall back to the Pages copy of the data until it answers (server/, outside this repository)`);
  const own = judge([view([waiting], [{ kind: "network", detail: "no answer while the page was checked " + SITE + "data/alerts.json" }]).problems[0]]);
  assert.equal(own.problems.length, 1);
  assert.deepEqual(own.live, []);
  assert.deepEqual(judge([waiting]).problems, [], "the service's own wait is not a failed tile of another site");
});

test("the checks wait for a strip that is still loading, and no longer than STRIP_WAIT", async () => {
  // #271: while the live service is down every strip lives on the copy on Pages, which the page asks for only
  // once the service's 2.5 s are over. On one view of 54 it had not answered when the checks ran, 3.5 s after
  // the load event, and the report filed the fallback at work as «status strip: Ładowanie…».
  // The page is asked for its strip through the real expression, answered from a stub document at each poll.
  const doc = (strip, checked) => ({ querySelector: (s) => (s === "#strip" ? strip : s === "#strip .checked" ? checked : null) });
  const loading = doc({}, { textContent: "  " }), done = doc({}, { textContent: "sprawdzono 17:31" });
  const failed = doc({}, { textContent: "data/alerts.json: 503" }), noStrip = doc(null, null);
  const page = (states) => {
    let polls = 0;
    return { get polls() { return polls; }, send: async (_m, p) => {
      assert.equal(p.returnByValue, true);
      const value = new Function("document", "return " + p.expression)(states[Math.min(polls++, states.length - 1)]);
      return { result: { value } };
    } };
  };
  const slow = page([loading, loading, loading, done]); // the copy answers on the third poll
  await settle(slow, 1, { wait: 1000, every: 5 });
  assert.equal(slow.polls, 4, "asked again until the strip is filled in");
  for (const [name, state] of [["filled in", done], ["failed", failed], ["absent", noStrip]]) {
    const once = page([state]);
    await settle(once, 1, { wait: 1000, every: 5 });
    assert.equal(once.polls, 1, `a strip that is ${name} is not waited for`);
  }
  const gone = { polls: 0, send: async () => { gone.polls++; return { exceptionDetails: { text: "Cannot find context with specified id" } }; } };
  await settle(gone, 1, { wait: 1000 });
  assert.equal(gone.polls, 1, "a page that went away is not asked again");
  const dead = page([loading]);
  const t0 = Date.now();
  const wait = 60, every = 5;
  await settle(dead, 1, { wait, every });
  assert.ok(Date.now() - t0 >= 55, `a strip that never fills: the whole wait, then the checks (${Date.now() - t0} ms)`);
  // half the polls the cadence allows, not its ideal count: a 5 ms timer a few ms late on a loaded runner
  // (CI runs the test files in parallel) is no defect of settle(), and one or two polls still fail this
  assert.ok(dead.polls >= Math.floor(wait / every / 2) && dead.polls <= 20, `asked every ${every} ms for ${wait} ms: ${dead.polls} polls`);
});

test("SETTLE and STRIP_WAIT follow the waits of docs/common.js and stay bounded", () => {
  const common = readFileSync(new URL("../docs/common.js", import.meta.url), "utf8");
  const liveWait = Number(common.match(/fetch\(API \+ "\/alerts"[^\n]*AbortSignal\.timeout\((\d+)\)/)[1]);
  const copyWait = Number(common.match(/const COPY_WAIT = (\d+)/)[1]);
  // the copy on Pages, asked once the service's wait is over, gets a few seconds to answer before it is judged...
  assert.ok(SETTLE + STRIP_WAIT >= liveWait + 5000, `${SETTLE} + ${STRIP_WAIT} ms is not the service's ${liveWait} ms and five seconds more`);
  // ...but not its whole wait: a copy that uses that up is a problem to report
  assert.ok(STRIP_WAIT < copyWait, `${STRIP_WAIT} ms waits out the copy's whole wait of ${copyWait} ms`);
  // 56 views (28 paths, two viewports) of a strip that never fills add under eight minutes to the run, inside the
  // workflow's limit of 25
  assert.ok(56 * STRIP_WAIT < 8 * 60000, `${STRIP_WAIT} ms on 56 views is more than eight minutes`);
  // wired after the load event's settle and before the checks
  const v = src.slice(src.indexOf("async function visit("), src.indexOf("// The HTML of each page"));
  const settleAt = v.indexOf("await settle(cdp, sid);");
  assert.ok(v.indexOf("await sleep(SETTLE);") < settleAt && settleAt < v.indexOf("for (const [kind, expr] of"), "visit() no longer settles the strip between SETTLE and the checks");
});

// #271, 28.11 23:03 UTC: the view «Mapa, link do miejsca i zdjęcia (powódź 2024)» (?podklad=esri, zoom 15,
// ?zdjecie=2025-04-24) got one content line, «?zdjecie=2025-04-24 did not pick the Esri release of 24.04.2025», and
// no failed request of Esri: #wayback was still empty when the checks ran, 3.5 s after the load event, because the
// tilemap walk of the tile of the view (docs/wayback.js, one request per distinct image) was in flight. The view on
// the same base at country zoom, with a short walk, passed the same run.
test("a view on the Esri base waits for its Wayback list, and no longer than LIST_WAIT", async () => {
  // The page is asked through the real expression, answered from a stub page at each poll.
  const page = (states) => {
    let polls = 0;
    return { get polls() { return polls; }, send: async (_m, p) => {
      assert.equal(p.returnByValue, true);
      assert.equal(p.expression, LIST_PENDING);
      const s = states[Math.min(polls++, states.length - 1)];
      const document = { querySelector: (sel) => (sel === "#wayback option" ? s.option : null) };
      const location = { search: s.search };
      return { result: { value: new Function("document", "location", "return " + p.expression)(document, location) } };
    } };
  };
  const esri = "?podklad=esri&srodek=50.5650,17.9650&zoom=15&zdjecie=2025-04-24";
  const late = page([{ search: esri, option: null }, { search: esri, option: null }, { search: esri, option: {} }]);
  await settle(late, 1, { wait: 1000, every: 5, pending: LIST_PENDING });
  assert.equal(late.polls, 3, "asked again until the list is filled in");
  for (const [name, state] of [["filled in", { search: esri, option: {} }], ["on another base", { search: "?podklad=nasa", option: null }], ["with no base in the address", { search: "", option: null }]]) {
    const once = page([state]);
    await settle(once, 1, { wait: 1000, every: 5, pending: LIST_PENDING });
    assert.equal(once.polls, 1, `a list that is ${name} is not waited for`);
  }
  const gone = { polls: 0, send: async () => { gone.polls++; return { exceptionDetails: { text: "Cannot find context with specified id" } }; } };
  await settle(gone, 1, { wait: 1000, pending: LIST_PENDING });
  assert.equal(gone.polls, 1, "a page that went away is not asked again");
  const dead = page([{ search: esri, option: null }]);
  const t0 = Date.now();
  const wait = 60, every = 5;
  await settle(dead, 1, { wait, every, pending: LIST_PENDING });
  assert.ok(Date.now() - t0 >= 55, `a list that never comes (Esri down): the whole wait, then the checks (${Date.now() - t0} ms)`);
  assert.ok(dead.polls >= Math.floor(wait / every / 2) && dead.polls <= 20, `asked every ${every} ms for ${wait} ms: ${dead.polls} polls`);
  // wired after the strip's wait and before the checks, with its own bound and expression; bounded for the four
  // views of the run that open on that base (two pages, two viewports), where Esri down would cost the whole wait
  const v = src.slice(src.indexOf("async function visit("), src.indexOf("// The HTML of each page"));
  const listAt = v.indexOf("await settle(cdp, sid, { wait: LIST_WAIT, pending: LIST_PENDING });");
  assert.ok(v.indexOf("await settle(cdp, sid);") < listAt && listAt < v.indexOf("for (const [kind, expr] of"), "visit() no longer waits for the Wayback list between the strip and the checks");
  assert.ok(4 * LIST_WAIT < 60000, `${LIST_WAIT} ms on the four views on that base is more than a minute`);
});

// #271, 28.11 13:26 UTC: the first view of the run got a network line, net::ERR_CERT_VERIFIER_CHANGED on the address of
// its own main document, and nothing else: the view loaded, its strip filled in and its check passed. The browser aborts a
// certificate verification when it replaces its verifier underneath it, and recovers from it itself: a start-up race of
// the checking browser, not the site's certificate, and the 53 other views of the same address were fine.
const CHANGED = "net::ERR_CERT_VERIFIER_CHANGED";

test("only the browser's own certificate-verifier error, and only on the main document, is held apart from the view's failures", () => {
  assert.match(CHANGED, BROWSER_TRANSIENT);
  // the site's or the network's, reported as before: a certificate the browser does not trust, a wrong address, a
  // reset connection, a timeout, the abort of a page that goes away, and no error text at all
  for (const text of ["net::ERR_CERT_DATE_INVALID", "net::ERR_CERT_AUTHORITY_INVALID", "net::ERR_CERT_COMMON_NAME_INVALID", "net::ERR_NAME_NOT_RESOLVED",
    "net::ERR_CONNECTION_RESET", "net::ERR_TIMED_OUT", "net::ERR_ABORTED", ""]) {
    assert.doesNotMatch(text, BROWSER_TRANSIENT, text);
  }
  const doc = "1:1", redirect = "1:1", data = "1:2"; // Network.requestWillBeSent: a redirect comes again under the same id
  assert.equal(isBrowserTransient(doc, doc, CHANGED), true);
  assert.equal(isBrowserTransient(redirect, doc, CHANGED), true);
  assert.equal(isBrowserTransient(data, doc, CHANGED), false, "a data file's request with the same error is a failed request");
  assert.equal(isBrowserTransient(doc, doc, "net::ERR_CERT_DATE_INVALID"), false);
  assert.equal(isBrowserTransient(doc, null, CHANGED), false, "before any Document of the view was seen");
});

test("visit() holds that failure apart and reports it when the view does not load or its checks find something", () => {
  const v = src.slice(src.indexOf("async function visit("), src.indexOf("// The HTML of each page"));
  const wired = (code) => assert.ok(v.includes(code), "visit() no longer has: " + code);
  wired('if (p.type === "Document" && !docId) docId = p.requestId;'); // the main document: the first Document of the view
  wired("if (isBrowserTransient(p.requestId, docId, p.errorText)) {"); // before the rule of every other failure
  wired("browserTransient.push({ kind: \"network\""); // held apart, not among the view's problems
  // The held failures reach the report in one place, read after the checks ran: when the view did not load, or when its
  // checks found something. Page.loadEventFired fires for the browser's error page too, so `loaded` alone would drop the
  // line from a view that really failed on this error; only a view that loaded and passed its checks keeps it out.
  const checks = v.indexOf("for (const [kind, expr] of [[\"content\", COMMON], [\"markup\", MARKUP], [\"content\", page.check]]) {");
  const held = v.indexOf("if (!loaded || problems.length > before) problems.push(...browserTransient);");
  assert.ok(checks >= 0, "visit() no longer has its checks loop");
  assert.ok(held > checks && held < v.indexOf("for (const { url, type } of pending.values())"), "visit() no longer adds the browser's own failure after its checks ran, by what they found");
  assert.equal(v.split("problems.push(...browserTransient").length - 1, 1, "visit() adds the browser's own failure in more than one place, or in none");
  // `before` counts the view's problems after its load wait and just before its checks: the timeout line is in it, what the checks find is not
  const counted = v.indexOf("const before = problems.length;");
  assert.ok(counted > v.indexOf("if (!loaded) problems.push({ kind: \"timeout\"") && counted < checks, "visit() no longer counts the view's problems between its load wait and its checks");
});

// #271, Site check run 48442056657 (10.12.2026): Chrome printed two dbus errors and no DevTools address in 20 s,
// main() threw and the run posted no report and started no fixer, while the mobile audit's Chrome, started on the
// same runner a minute later, did. A start that gives no address is tried once more (started()).
// a Chrome that says nothing until the test speaks for it on its stderr; kill() is written down
const chrome = () => {
  const proc = new EventEmitter();
  proc.stderr = new EventEmitter();
  const killed = [];
  proc.kill = (sig) => { killed.push(sig); return true; };
  return { proc, killed };
};

test("devtools() gives the address Chrome prints on its stderr, once, and then listens no more", async () => {
  const { proc } = chrome();
  const said = devtools(proc, START_WAIT);
  proc.stderr.on("data", () => {});
  proc.stderr.emit("data", "[2451:2484:1210/004233.303536:ERROR:dbus/bus.cc:405] Failed to connect to the bus\n");
  proc.stderr.emit("data", "DevTools listening on ws://127.0.0.1:9/devtools/browser/ab\n");
  proc.stderr.emit("data", "DevTools listening on ws://127.0.0.1:10/devtools/browser/cd\n");
  assert.equal(await said, "ws://127.0.0.1:9/devtools/browser/ab");
  assert.equal(proc.stderr.listenerCount("data"), 1, "a listener of another's stays; the one of devtools() is taken off");
});

test("devtools() rejects with the end of what Chrome printed when no address comes in time", async () => {
  const { proc } = chrome();
  const said = devtools(proc, 30);
  proc.stderr.emit("data", "Failed to connect to the bus: Could not parse server address\n");
  await assert.rejects(said, { message: /^Chrome did not start: .*Failed to connect to the bus: Could not parse server address\n$/ });
  assert.equal(proc.stderr.listenerCount("data"), 0);
});

test("a start of Chrome that gives no address in time is tried once more; the failed one is killed and its profile removed", async () => {
  assert.equal(START_TRIES, 2);
  const first = chrome(), second = chrome();
  const dir = mkdtempSync(join(tmpdir(), "site-check-test-"));
  const starts = [{ proc: first.proc, dir, ws: devtools(first.proc, 20) }, { proc: second.proc, dir, ws: Promise.resolve("ws://second") }];
  const browser = await started(() => starts.shift());
  assert.equal(browser.ws, "ws://second");
  assert.equal(browser.proc, second.proc);
  assert.equal(browser.dir, dir);
  assert.deepEqual(first.killed, ["SIGKILL"]);
  assert.deepEqual(second.killed, [], "the start that answered is the browser's: main() kills it at the end");
  assert.equal(existsSync(dir), false, "the profile of the failed start is removed");
});

test("when no start gives an address, the last error is thrown and every start is killed", async () => {
  const ones = [chrome(), chrome()];
  const starts = ones.map((c, i) => ({ proc: c.proc, dir: join(tmpdir(), "site-check-test-none-" + i), ws: Promise.reject(new Error("Chrome did not start: " + i)) }));
  await assert.rejects(started(() => starts.shift()), { message: "Chrome did not start: 1" });
  assert.deepEqual(ones.map((c) => c.killed), [["SIGKILL"], ["SIGKILL"]]);
});

test("a start that itself throws (no Chrome on the machine) is not tried again", async () => {
  let starts = 0;
  await assert.rejects(started(() => { starts++; throw new Error("Chrome not found; set CHROME"); }, 3), { message: "Chrome not found; set CHROME" });
  assert.equal(starts, 1);
});

test("main() starts its browser through started(): one start is one Chrome with its profile and devtools()", () => {
  const launch = src.slice(src.indexOf("const launch = () => started("), src.indexOf("class CDP"));
  assert.ok(launch.includes("return { proc, dir, ws: devtools(proc) };"), "one start gives its process, its profile and the promise of devtools()");
  assert.ok(/const \{ proc, dir, ws \} = await launch\(\);/.test(src), "main() still takes its browser from launch()");
  assert.equal((src.match(/DevTools listening on/g) || []).length, 1, "the address is read in one place");
});
