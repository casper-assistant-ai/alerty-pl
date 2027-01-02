// Alerty RCB — shared by the map, the history and the analytics pages.
"use strict";

// The site is served over HTTPS only: the API's CORS allows only https origins, and push
// notifications need a secure context. Move plain-http visitors to https at once.
if (typeof location !== "undefined" && location.protocol === "http:" &&
    !/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) {
  location.replace("https://" + location.host + location.pathname + location.search + location.hash);
}

const RCB = (() => {
  // the categories in the page's language (cat.* in docs/i18n.js), filled once the language code below is known
  const CAT = {};
  // map priority: when several alerts cover one powiat, the first category here wins
  const PRIORITY = ["air", "chemical", "fire", "ordnance", "weather", "water", "drill", "other"];
  const VOIV = {
    dolnoslaskie: "dolnośląskie", "kujawsko-pomorskie": "kujawsko-pomorskie", lubelskie: "lubelskie",
    lubuskie: "lubuskie", lodzkie: "łódzkie", malopolskie: "małopolskie", mazowieckie: "mazowieckie",
    opolskie: "opolskie", podkarpackie: "podkarpackie", podlaskie: "podlaskie", pomorskie: "pomorskie",
    slaskie: "śląskie", swietokrzyskie: "świętokrzyskie", "warminsko-mazurskie": "warmińsko-mazurskie",
    wielkopolskie: "wielkopolskie", zachodniopomorskie: "zachodniopomorskie",
  };
  // the month names in the page's language (month.1 … month.12), filled with CAT below
  const MONTHS = [];

  // The live service (casper-infra deploy/alerty-api): polls gov.pl every 20 s and streams new alerts.
  // localStorage "alerty-api" overrides it for local testing.
  const API = (typeof localStorage !== "undefined" && localStorage.getItem("alerty-api")) ||
    "https://alerty-pl-cao.polandcentral.cloudapp.azure.com/alerty";
  const TEST = typeof location !== "undefined" && new URLSearchParams(location.search).has("test");

  const $ = (s, root = document) => root.querySelector(s);
  const color = (c) => `var(--${c})`;

  // ms: a request still waiting after that long is given up (the copy on Pages in liveData); the other
  // data files, an archive of several MB among them, may take as long as a slow link needs.
  // A request that fetch itself drops (a TypeError, "Failed to fetch": the connection, not an answer) is asked
  // once more before the page gives up, like the Leaflet script below: one dropped request on a phone must not
  // end the map page in the strip's error (#258). The page's own timeout and an HTTP status are answers: no retry.
  // stop: a signal that ends the request sooner when it aborts (the copy's requests, once the live service has
  // answered first); a browser without AbortSignal.any lets them run out, to the same result.
  const waited = (ms, stop) => (!ms ? undefined
    : stop && AbortSignal.any ? AbortSignal.any([AbortSignal.timeout(ms), stop]) : AbortSignal.timeout(ms));
  // Blog pages live under /blog/ and load this file as ../common.js or ../../common.js; data/ and geo/
  // stay at the site root. Language copies live under /uk/ and /en/ and load ../common.js.
  // Existing pages load common.js from the root, so the prefix is empty.
  // Tests stub querySelector, so they still see the bare "data/alerts.json" URL.
  function sitePath(url) {
    if (!url || /^[a-z][a-z0-9+.-]*:/i.test(url) || url.startsWith("/") || url.startsWith("?")) return url;
    const el = typeof document !== "undefined" && typeof document.querySelector === "function"
      ? document.querySelector('script[src$="common.js"]') : null;
    const src = el && typeof el.getAttribute === "function" ? (el.getAttribute("src") || "") : "";
    const cut = src.lastIndexOf("common.js");
    return (cut >= 0 ? src.slice(0, cut) : "") + url;
  }
  async function getJSON(url, ms, stop) {
    let r;
    for (let attempt = 0; ; attempt++) {
      try {
        r = await fetch(sitePath(url) + "?t=" + Math.floor(Date.now() / 60000), { cache: "no-store", signal: waited(ms, stop) });
      } catch (e) {
        if (attempt === 0 && e instanceof TypeError) continue;
        throw new Error(url + ": " + (e && e.name === "TimeoutError" ? "timeout" : e.message), { cause: e });
      }
      break;
    }
    if (!r.ok) throw new Error(url + ": " + r.status);
    return r.json();
  }

  // A URL that the browser would run as code is never written into an href or a src, whatever the source (an
  // alert's URL or title, a place's name): relative links and other schemes, like the shelters' geo:, pass.
  // The browser reads a URL after dropping every tab, LF and CR in it and trimming its leading C0 controls and
  // spaces, so the value is read that way before its scheme is tested: "java\tscript:" and "\x01javascript:" are
  // refused as well. The leading class takes every control character (C0, DEL, C1) and a space, more than a
  // browser trims: the guard refuses more and never less.
  const UNSAFE_SCHEME = /^[\p{Cc} ]*(javascript|data|vbscript):/iu;
  const unsafeURL = (v) => UNSAFE_SCHEME.test(String(v).replace(/[\t\n\r]/g, ""));

  function h(tag, attrs = {}, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "text") e.textContent = v;
      else if (k === "style") e.style.cssText = v;
      else if ((k === "href" || k === "src") && unsafeURL(v)) continue;
      else e.setAttribute(k, v);
    }
    for (const k of kids) if (k != null) e.append(k);
    return e;
  }

  const swatch = (cat) => h("i", { class: "sw", style: `--c:${color(cat)}`, "aria-hidden": "true" });

  // Leaflet sits in the map pages' <script defer> row before this file, but one dropped request on a phone
  // leaves it unloaded and kills the page with "L is not defined". Wait for it, retrying the script once.
  function leaflet() {
    if (typeof L !== "undefined") return Promise.resolve(L);
    return new Promise((ok, bad) => {
      const miss = () => bad(new Error(t("err.leaflet")));
      const s = document.createElement("script");
      s.src = "vendor/leaflet/leaflet.js";
      const late = setTimeout(() => { s.remove(); miss(); }, 15000);
      s.onload = () => { clearTimeout(late); ok(L); };
      s.onerror = () => { clearTimeout(late); s.remove(); miss(); };
      document.head.append(s);
    });
  }

  // the street map under the points: Esri's grey canvas (no key needed) with its place names in a pane of their
  // own, grey to match the device's colour scheme. The map and the shelters page each carried this function
  // and its two constants; a page passes Leaflet (global L once leaflet() kept its promise) and its
  // MediaQueryList of prefers-color-scheme.
  const CANVAS = "https://services.arcgisonline.com/ArcGIS/rest/services/Canvas";
  const CANVAS_ATTR = "Esri, HERE, Garmin, © OpenStreetMap";
  const canvasLayer = (Leaflet, dark) => {
    const tone = dark.matches ? "Dark" : "Light";
    return Leaflet.layerGroup([
      Leaflet.tileLayer(`${CANVAS}/World_${tone}_Gray_Base/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 19, maxNativeZoom: 16, attribution: CANVAS_ATTR }),
      Leaflet.tileLayer(`${CANVAS}/World_${tone}_Gray_Reference/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 19, maxNativeZoom: 16, pane: "labels" }),
    ]);
  };

  // The k nearest points of a grid of square cells (the shelters': cells of 0.25°, data/shelters/). The
  // shelters page carried these two functions next to its own loading of the cells; a page passes the size of
  // a cell in degrees and a cells(key) function giving the rows of the cell `row_col` ({lat, lon} each).
  // Rings of cells are read around the point's own until the k-th point found is closer than any cell not read
  // yet: a point of the next ring is at least ring × the shorter side of a cell away (8 rings, about 200 km).
  // Each point comes back with its distance d from the point, in km, the nearest first.
  const EARTH_KM = 6371.0088;
  const rad = (d) => d * Math.PI / 180;
  function km(lat1, lon1, lat2, lon2) {
    const x = Math.sin(rad(lat2 - lat1) / 2) ** 2 +
      Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lon2 - lon1) / 2) ** 2;
    return 2 * EARTH_KM * Math.asin(Math.min(1, Math.sqrt(x)));
  }
  async function nearestPoints(lat, lon, k, cell, cells) {
    const [r0, c0] = [Math.floor(lat / cell), Math.floor(lon / cell)];
    const cellKmLat = cell * 111.2;
    const cellKmLon = cell * 111.2 * Math.cos(rad(lat));
    let found = [];
    for (let ring = 0; ring <= 8; ring++) {
      const keys = [];
      for (let r = r0 - ring; r <= r0 + ring; r++)
        for (let c = c0 - ring; c <= c0 + ring; c++)
          if (Math.max(Math.abs(r - r0), Math.abs(c - c0)) === ring) keys.push(`${r}_${c}`);
      const rows = (await Promise.all(keys.map(cells))).flat();
      found = found.concat(rows.map((p) => ({ ...p, d: km(lat, lon, p.lat, p.lon) })));
      found.sort((a, b) => a.d - b.d);
      // everything within this distance is already read
      const safe = ring * Math.min(cellKmLat, cellKmLon);
      if (found.length >= k && found[k - 1].d <= safe) break;
    }
    return found.slice(0, k);
  }

  // ---------- the navigation sheet of the shelters page (docs/shelters.js; shared with tests/common.test.mjs) ----------
  // Up to this distance from the visitor, in km, the map apps are asked for a walking route; beyond it, for a
  // driving one. The sheet's own line on the route (shel.route.walk / shel.route.drive) reads the same number.
  const WALK_KM = 2.5;
  // shelterNavLinks(point, me, platform, labels): the links the sheet under «Nawiguj» offers, in the order of the
  // visitor's device. platform is "android" (the geo: link comes first: the system asks which installed map app
  // to open), "ios" (Apple Maps first: iOS has no such chooser, so the sheet is the chooser) or anything else
  // (Google Maps first: a desktop opens a web page). me is the visitor's location { lat, lon } or null: without
  // it no distance is known, so the apps are set to driving and OpenStreetMap gets a pin of the point instead of
  // a route. labels holds the page's texts: point (a point with no address), phone and phoneSub (the first entry
  // on Android). Each entry is { name, href, main, sub? }; main marks the sheet's primary link.
  function shelterNavLinks(point, me, platform, labels) {
    const ll = `${point.lat},${point.lon}`;
    const d = me ? km(me.lat, me.lon, point.lat, point.lon) : null;
    const walk = d != null && d <= WALK_KM;
    const name = point.addr || labels.point;
    const apple = { name: "Apple Maps", href: `https://maps.apple.com/?daddr=${ll}&dirflg=${walk ? "w" : "d"}&q=${encodeURIComponent(name)}` };
    const google = { name: "Google Maps", href: `https://www.google.com/maps/dir/?api=1&destination=${ll}&travelmode=${walk ? "walking" : "driving"}` };
    const waze = { name: "Waze", href: `https://waze.com/ul?ll=${ll}&navigate=yes` };
    const osm = { name: "OpenStreetMap", href: me
      ? `https://www.openstreetmap.org/directions?engine=${walk ? "fossgis_osrm_foot" : "fossgis_osrm_car"}&route=${me.lat.toFixed(5)},${me.lon.toFixed(5)};${ll}`
      : `https://www.openstreetmap.org/?mlat=${point.lat}&mlon=${point.lon}#map=18/${point.lat}/${point.lon}` };
    if (platform === "android") return [{ name: labels.phone, sub: labels.phoneSub, href: `geo:${ll}?q=${ll}(${encodeURIComponent(name)})`, main: true }, google, waze, osm];
    if (platform === "ios") return [{ ...apple, main: true }, google, waze];
    return [{ ...google, main: true }, osm, apple];
  }

  // ---------- the address search of the shelters page (docs/shelters.js; shared with tests/common.test.mjs) ----------
  // geocodeQuery(q): the Nominatim request for a place in Poland: five results, Poland only, in Polish, no
  // address breakdown (the page keeps its own short label instead, placeLabel below).
  const geocodeQuery = (q) => new URLSearchParams({
    q, format: "jsonv2", countrycodes: "pl", limit: "5", "accept-language": "pl", addressdetails: "0",
  }).toString();
  // placeLabel(display_name): the Nominatim name shortened for the page: «Polska», every «województwo ...» part
  // and every postal code dropped, at most three of the remaining parts kept.
  const placeLabel = (displayName) => String(displayName).split(", ")
    .filter((part) => !/^(Polska|województwo |\d\d-\d{3}$)/.test(part)).slice(0, 3).join(", ");

  const pad = (n) => String(n).padStart(2, "0");
  const fmtDay = (d) => `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
  // "2026-11-07" -> "07.11.2026"
  const fmtISO = (iso) => iso.split("-").reverse().join(".");
  const fmtShort = (d) => `${pad(d.getDate())}.${pad(d.getMonth() + 1)} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const fmtTime = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  // a full ISO stamp -> "d.mm.yyyy, hh:mm" in Warsaw time, whatever the visitor's clock;
  // "" for anything new Date cannot read, so callers can fall back to the plain date
  let WARSAW = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", day: "2-digit", month: "2-digit",
    year: "numeric", hour: "2-digit", minute: "2-digit" });
  const fmtStamp = (iso) => { const d = new Date(iso); return isNaN(d.getTime()) ? "" : WARSAW.format(d); };
  // homepage freshness: "2 stycznia 2027, 16:37" in the page language, Europe/Warsaw
  const fmtFreshness = (iso, code = lang()) => {
    const d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    const parts = {};
    for (const p of new Intl.DateTimeFormat(loc(code), {
      timeZone: "Europe/Warsaw", day: "numeric", month: "long", year: "numeric",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(d)) parts[p.type] = p.value;
    return `${Number(parts.day)} ${parts.month} ${parts.year}, ${String(parts.hour).padStart(2, "0")}:${String(parts.minute).padStart(2, "0")}`;
  };
  // an alert without an hour on gov.pl starts at 00:00: show the day only
  const hasTime = (iso) => !/T00:00:00/.test(iso);

  // ---------- the analytics page (docs/analytics.js; shared with tests/common.test.mjs) ----------
  // Period windows, time-chart bars and the hour chart all use Poland's calendar (Europe/Warsaw), whatever the
  // visitor's clock: a 23:30 Warsaw alert must stay in its Polish day/week/month in Tokyo, and at 00:30 Warsaw
  // "today" must already be the new Polish day in New York.
  const DAY = 86400000;
  const WARSAW_DAY = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit" });
  const warsawDay = (d) => WARSAW_DAY.format(d instanceof Date ? d : new Date(d));
  const isoToUTC = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)); };
  const addDaysISO = (iso, n) => { const d = isoToUTC(iso); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const mondayISO = (iso) => { const d = isoToUTC(iso); d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7)); return d.toISOString().slice(0, 10); };
  const nextMonthISO = (ym) => { const [y, m] = ym.split("-").map(Number); return m === 12 ? `${y + 1}-01` : `${y}-${pad(m + 1)}`; };
  // analyticsPeriod(all, period, now): the rows whose span meets the period's days (overlapping, #385), the same
  // number of days before it (prev), the first ISO day in Poland's calendar (from) and the span in days.
  // "all" returns the whole archive (sorted newest-first as analytics.js loads it), with prev: null.
  function analyticsPeriod(all, period, now = new Date()) {
    const last = warsawDay(now);
    if (period === "all") {
      const oldest = all[all.length - 1];
      const from = oldest ? warsawDay(oldest.started_at) : last;
      const days = oldest ? Math.max(1, Math.round((now - new Date(oldest.started_at)) / DAY)) : 1;
      return { rows: all, from, prev: null, days };
    }
    const from = addDaysISO(last, 1 - period);
    return {
      rows: overlapping(all, from, last, last),
      prev: overlapping(all, addDaysISO(last, 1 - 2 * period), addDaysISO(last, -period), last),
      from,
      days: period,
    };
  }
  // analyticsBins(cur, period, now): { unit, bins }, stacked { k, air, rest } bars from cur.from to today in
  // Poland's calendar: daily ISO keys (YYYY-MM-DD) for 90 days, Monday-start weekly keys for 365 days, and
  // monthly keys (YYYY-MM) for "all".
  function analyticsBins(cur, period, now = new Date()) {
    const unit = period === 90 ? "day" : period === 365 ? "week" : "month";
    const last = warsawDay(now);
    const fromISO = typeof cur.from === "string" ? cur.from : warsawDay(cur.from);
    const keyOf = (iso) => unit === "day" ? iso : unit === "week" ? mondayISO(iso) : iso.slice(0, 7);
    const step = (k) => unit === "day" ? addDaysISO(k, 1) : unit === "week" ? addDaysISO(k, 7) : nextMonthISO(k);
    const end = unit === "month" ? last.slice(0, 7) : last;
    const bins = [];
    for (let at = keyOf(fromISO); at <= end; at = step(at)) bins.push({ k: at, air: 0, rest: 0 });
    const idx = new Map(bins.map((b, i) => [b.k, i]));
    for (const a of cur.rows) {
      const i = idx.get(keyOf(warsawDay(a.started_at)));
      if (i == null) continue;
      bins[i][a.category === "air" ? "air" : "rest"]++;
    }
    return { unit, bins };
  }
  // Its caption promises the hour of the first message in Polish time (ana.hourSub), so an alert is counted in the
  // hour Poland had, whatever the visitor's clock. The page binned with the browser's getHours(): a visitor in
  // London saw an alert of 23:30 in the bar of 22 in winter, one in New York in the bar of 17.
  const WARSAW_HOUR = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", hour: "numeric", hourCycle: "h23" });
  // hourBins(rows): { bins, n }, the 24 bins { air, rest } of the chart (air threats apart, every other category in
  // rest) and n, the number of rows that fell in one; a row whose started_at holds T00:00:00 has no hour on gov.pl
  // (hasTime) and is in none of them.
  function hourBins(rows) {
    const bins = Array.from({ length: 24 }, () => ({ air: 0, rest: 0 }));
    let n = 0;
    for (const a of rows) {
      if (!hasTime(a.started_at)) continue;
      bins[Number(WARSAW_HOUR.format(new Date(a.started_at)))][a.category === "air" ? "air" : "rest"]++;
      n++;
    }
    return { bins, n };
  }

  function duration(iso) {
    const min = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000));
    if (min < 60) return t("dur.min", { m: min });
    const hrs = Math.floor(min / 60);
    return hrs < 48 ? t("dur.hm", { h: hrs, m: min % 60 }) : tn(Math.floor(hrs / 24), "dur.days");
  }

  // powiat id -> "pow. zgorzelecki" or "Wrocław" (geo/names.json); pages await names() before rendering
  let NAMES = {}, namesP = null;
  const names = () => namesP || (namesP = getJSON("geo/names.json").then((d) => { NAMES = d.powiaty || {}; })
    .catch(() => {}));

  // up to three items, then "i N inne"
  const few = (xs) => xs.length > 3 ? t("reg.more", { list: xs.slice(0, 3).join(", "), n: xs.length - 3 }) : xs.join(", ");
  // "pow. zgorzelecki" of geo/names.json in the page's language (a city powiat has no prefix)
  const powName = (n) => n.startsWith("pow. ") ? t("reg.pow", { name: n.slice(5) }) : n;

  // "woj. dolnośląskie · pow. zgorzelecki · gm. Pieńsk"; a powiat with no known name is counted
  function regionText(voivodeships, powiaty, gminy = []) {
    if (!voivodeships.length) return t("reg.unknown");
    const parts = [t("reg.voiv", { list: few(voivodeships.map((v) => VOIV[v] || v)) })];
    if (powiaty.length) {
      const known = powiaty.map((p) => NAMES[p]).filter(Boolean);
      parts.push(known.length === powiaty.length ? few(known.map(powName)) : tn(powiaty.length, "reg.powiaty"));
    }
    if (gminy && gminy.length) parts.push(t("reg.gm", { list: few(gminy) }));
    return parts.join(" · ");
  }

  // ---------- the period of the map page (shared with tests/period.test.mjs) ----------
  // a real calendar day written YYYY-MM-DD ("2026-02-31" and "2026-13-01" are not)
  const isISO = (v) => /^\d{4}-\d\d-\d\d$/.test(v || "") && !isNaN(Date.parse(v + "T12:00:00Z")) &&
    new Date(v + "T12:00:00Z").toISOString().slice(0, 10) === v;

  // ?od=…&do=… is a period, the old ?dzien=… one day, ?od= alone runs to today; anything else is today
  function periodFromQuery(search, today) {
    const q = new URLSearchParams(search);
    const to = isISO(q.get("do")) ? q.get("do") : isISO(q.get("dzien")) ? q.get("dzien") : today;
    const from = isISO(q.get("od")) ? q.get("od") : to;
    return { from, to };
  }

  // today's map opens in the Live view, only the alerts that are on now (CAS-432: the owner's default since
  // 30.11.2026); ?tryb=24h opens «24 h», every alert of today and of the last 24 hours. Old ?tryb=live links stay Live.
  // The view only matters for today: a link with a past day or a period paints that period either way
  function liveFromQuery(search) {
    return new URLSearchParams(search).get("tryb") !== "24h";
  }

  // a period inside the archive [start, today]: swapped when backwards, cut at both ends
  function clampPeriod(from, to, start, today) {
    if (from > to) [from, to] = [to, from];
    if (from < start) from = start;
    if (to > today) to = today;
    if (to < start) to = start;
    if (from > today) from = today;
    if (from > to) from = to;
    return { from, to };
  }

  // ---------- the base layer of the map page ----------
  // ?podklad=mapa|esri|sentinel|nasa names one of the radio boxes of index.html (BASES, in their order). No
  // parameter (or an empty value) is the grey canvas, "mapa"; a value that names no base is null, so the page
  // keeps its default base and never hands such a value to setBase, whose last branch is the Wayback imagery (#178)
  const BASES = ["mapa", "esri", "sentinel", "nasa"];
  function baseFromQuery(search) {
    const v = new URLSearchParams(search).get("podklad");
    return v === null || v === "" ? "mapa" : BASES.includes(v) ? v : null;
  }

  // ---------- the view of the map page in its URL (docs/app.js; shared with tests/view.test.mjs) ----------
  // ?srodek=lat,lng&zoom=z opens that place, and the page writes the two back after every move and zoom, so the
  // address bar is always a link to what is on the screen. These three lived in docs/app.js, which needs Leaflet and
  // the page on load, so nothing ran them under node (dev-task #433).
  // readView(q): { center: [lat, lng], zoom } of the link's query (q a URLSearchParams), or null for garbage: it takes
  // two finite numbers, |lat| at most 85 and |lng| at most 180. The zoom is held to 4–19, the map's own bounds, and
  // is 13 when missing or not a number.
  function readView(q) {
    const ll = (q.get("srodek") || "").split(",").map(Number), z = Number(q.get("zoom"));
    if (ll.length !== 2 || !ll.every(Number.isFinite) || Math.abs(ll[0]) > 85 || Math.abs(ll[1]) > 180) return null;
    return { center: ll, zoom: Number.isFinite(z) && q.get("zoom") ? Math.max(4, Math.min(19, z)) : 13 };
  }
  // the view as both links write it: srodek with 5 decimals and zoom with 2 (the centre as Leaflet's getCenter()
  // gives it, lat and lng; the zoom as getZoom())
  function viewParams(center, zoom) {
    return { srodek: `${center.lat.toFixed(5)},${center.lng.toFixed(5)}`, zoom: String(+zoom.toFixed(2)) };
  }
  // viewURL(href, view): the href with the view written into it. view is { center, zoom, base, wbPin, s2Pin }.
  // podklad goes unless the base is mapa; zdjecie stays only on esri with a pinned release and s2 only on sentinel
  // with a pinned day; lang is dropped (the language is the path); every other parameter (od, do, pozary, …) stays.
  function viewURL(href, view) {
    const u = new URL(href), p = viewParams(view.center, view.zoom);
    u.searchParams.set("srodek", p.srodek);
    u.searchParams.set("zoom", p.zoom);
    u.searchParams.delete("lang");
    const { base, wbPin, s2Pin } = view;
    if (base === "mapa") u.searchParams.delete("podklad"); else u.searchParams.set("podklad", base);
    if (base === "esri" && wbPin) u.searchParams.set("zdjecie", wbPin); else u.searchParams.delete("zdjecie");
    if (base === "sentinel" && s2Pin) u.searchParams.set("s2", s2Pin); else u.searchParams.delete("s2");
    return u.href;
  }
  // compareQuery(center, zoom, list, release): the query of «Porównaj», which opens the same view on porownaj.html
  // with two dates: lewa is the release before the shown one (list is newest first, its items { id, date } as
  // wayback.js lists them) and prawa the shown one; at the oldest release the left is itself. With no list, or a
  // release that is not in it, there is no lewa and no prawa.
  function compareQuery(center, zoom, list, release) {
    const q = new URLSearchParams(viewParams(center, zoom)), items = list || [];
    const i = items.findIndex((r) => r.id === release);
    if (i >= 0) { q.set("lewa", items[Math.min(i + 1, items.length - 1)].date); q.set("prawa", items[i].date); }
    return q;
  }

  // ---------- the comparison page in its URL (docs/porownaj.js; shared with tests/common.test.mjs) ----------
  // porownaj.html writes its address bar after every move, so it is a link to the same comparison: the view as both
  // links write it (viewParams) and the days of the releases the two sides show, lewa and prawa. A side that shows
  // no release writes no day. compareBack is the link back to the map: the same view on the Esri imagery of the
  // release the right side shows, the query viewURL writes for base esri, relative to the page.
  function compareURL(href, center, zoom, left, right) {
    const u = new URL(href), p = viewParams(center, zoom);
    u.searchParams.set("srodek", p.srodek);
    u.searchParams.set("zoom", p.zoom);
    u.searchParams.delete("lang");
    if (left) u.searchParams.set("lewa", left);
    if (right) u.searchParams.set("prawa", right);
    return u;
  }
  function compareBack(center, zoom, right) {
    const q = new URLSearchParams({ podklad: "esri", ...viewParams(center, zoom) });
    if (right) q.set("zdjecie", right);
    return "./?" + q;
  }

  // ---------- the period of the history page ----------
  // ?od=…&do=… is read as the map reads it (one end alone: od runs on, do is that day), but with no "today"
  // to fall back on: no real date is the whole archive, and a backwards pair is swapped as the map shows it.
  function historyPeriod(search) {
    let { from, to } = periodFromQuery(search, null);
    if (from > to) [from, to] = [to, from];
    return { from, to };
  }

  // an archive row is in the period on its date, the day it was published; a missing end is open
  const inPeriod = (a, per) => (!per.from || a.date >= per.from) && (!per.to || a.date <= per.to);

  // ---------- the filter of the history page (shared with tests/history.test.mjs) ----------
  // The search field folds case, diacritics and ł: «powodz» finds «powódź», «lodz» finds «Łódź», «zima» finds «ZIMA»
  const foldText = (s) => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ł/g, "l");

  // An archive row passes the filters of the history page: the period (inPeriod), the category, the
  // voivodeship, the year and the search; an empty field narrows nothing. A powiat, deep-linked from the
  // analytics page as <województwo/powiat>, counts an alert that lists the powiat and one that covers its
  // whole voivodeship, as on the map. A powiat no alert lists (an unknown name after the slash too) keeps its
  // filter: the whole-voivodeship alerts of its voivodeship are shown, and those alone.
  function archiveMatches(a, f) {
    const q = foldText(String(f.q || "").trim());
    return inPeriod(a, f.period) &&
      (!f.cat || a.category === f.cat) &&
      (!f.voiv || a.voivodeships.includes(f.voiv)) &&
      (!f.year || a.date.startsWith(f.year)) &&
      (!f.powiat || a.powiaty.includes(f.powiat) || (a.whole || []).includes(f.powiat.split("/")[0])) &&
      (!q || foldText(a.title + " " + a.message).includes(q));
  }

  // the «pełna historia» links of the map page: a day or period the visitor chose is carried to the archive
  // page; today (its active alerts were published on other days, and the archive starts with today's rows)
  // and the whole archive open the plain page
  function historyLink(from, to, start, today) {
    const plain = (from === start && to === today) || (from === today && to === today);
    return plain ? "historia.html" : `historia.html?od=${from}&do=${to}`;
  }

  // an archived alert lasts from the day it started to the day of its last update (or today, while it is on)
  function span(a, today) {
    const start = a.started_at.slice(0, 10);
    let end = a.last_at && a.last_at.slice(0, 10) > start ? a.last_at.slice(0, 10) : start;
    if (a.status === "active" || a.status === "planned") end = today;
    return [start, end];
  }

  // ---------- one rule for the alerts of a period: the map's and the analytics page's (#385) ----------
  // The rows of an archive whose span overlaps the days from..to (ISO days, both in the period), newest first.
  // The map paints these (alertsOf below) and the analytics page counts them (inPeriod in analytics.js).
  // Taken by the start alone, the analytics page left out an alert that began before the period and was updated
  // in it, which the map showed for the same days.
  function overlapping(all, from, to, today) {
    return all.filter((a) => { const [s, e] = span(a, today); return s <= to && e >= from; })
      .sort((a, b) => b.started_at.localeCompare(a.started_at));
  }

  // ---------- the alerts of the map page: today in «Live» or «24 h», a past day or period (docs/app.js; shared with tests/common.test.mjs) ----------
  // Three rules that came from live incidents (#229, #231, CAS-429, CAS-432). They lived in docs/app.js, which
  // boots Leaflet on load, so nothing ran them under node. The page passes its state: archive (the copy on Pages),
  // live and liveActive (what the strip got: the alerts that are on now), the period, today and liveView («Live» on).
  // alertsOf(sel): the alerts of the period, for the list «Teraz». Today shows what is on now: the live list once
  // the strip answered; before it answers (the map is drawn first, #229), and when neither the service nor the
  // copy gave one, what the copy marks as on, the records strip() keeps from it too, newest first. Not every
  // alert that touched today, which showed as on now the ones that ended hours ago (#231). A past day or a period
  // shows every alert that touched it: the rule of the analytics page too (overlapping, #385).
  function alertsOf({ archive, live, liveActive, from, to, today }) {
    if (from === today && to === today) {
      if (live) return liveActive;
      return archive.filter((a) => a.status === "active" || a.status === "planned")
        .sort((a, b) => b.started_at.localeCompare(a.started_at));
    }
    return overlapping(archive, from, to, today);
  }
  // mapAlerts(sel): what the map paints: the period's alerts (alertsOf), and today in «24 h» (liveView false)
  // also every alert of today or of the last 24 hours, even one that has ended, so the map shows what the list
  // beside it shows (CAS-429: the 05:00 alert of 30.11 was in «Ostatnie 7 dni» and the map was empty). Those
  // come from the archive marked ended: true, to be painted lighter and still, each once: an id already among
  // the alerts on now is not repeated. The list «Teraz» stays the alerts that are on now (#231). «Live» paints
  // only those (CAS-432). nowMs: the page's clock, which the tests set.
  function mapAlerts({ archive, live, liveActive, from, to, today, liveView, nowMs = Date.now() }) {
    const on = alertsOf({ archive, live, liveActive, from, to, today });
    if (from !== today || to !== today || liveView) return on;
    const ids = new Set(on.map((a) => a.id)), since = nowMs - DAY;
    const recent = archive.filter((a) => {
      if (ids.has(a.id)) return false;
      const [, e] = span(a, today);
      const last = a.last_at || a.started_at;
      return e >= today || (hasTime(last) && new Date(last).getTime() >= since);
    }).map((a) => ({ ...a, ended: true }));
    return [...on, ...recent];
  }

  function plural(n, one, few, many) {
    const t = n % 10, tt = n % 100;
    if (n === 1) return one;
    return t >= 2 && t <= 4 && !(tt >= 12 && tt <= 14) ? few : many;
  }

  // live data first, the copy on GitHub Pages (Update data workflow) when the service does not answer in 2.5 s.
  // Every page's strip waits here, and so does everything the map page draws after its strip: a service that
  // hangs held «Ładowanie…» and an empty map for the whole wait (#229). The stream (live()) brings a later answer.
  // The copy has a wait of its own and is asked again once when it fails or stays silent: with none, one page view
  // of 26.11.2026 whose data/alerts.json never answered kept «Ładowanie…» for as long as the tab was open (#237).
  const COPY_WAIT = 10000;
  // stop: ends both requests of the copy when it aborts
  const copy = (stop) => Promise.all([getJSON("data/alerts.json", COPY_WAIT, stop), getJSON("data/meta.json", COPY_WAIT, stop)]);
  // A service that stays down makes every page view pay that wait (#271: 69 hours from 26.11.2026), so the page
  // remembers a service that gave nothing, for DOWN_WAIT, in one localStorage key shared by all tabs, and goes
  // straight to the copy in that time. The stream (live()) forgets it when the service answers again: a healthy
  // service is asked on every view as before, and only the first view of an outage waits.
  const DOWN_KEY = "alerty-api-down", DOWN_WAIT = 600000;
  const apiDown = () => {
    let t = 0;
    try { t = Date.parse(localStorage.getItem(DOWN_KEY) || ""); } catch (e) { /* no storage: asked as before */ }
    return t > 0 && Date.now() - t < DOWN_WAIT;
  };
  const apiFailed = () => { try { localStorage.setItem(DOWN_KEY, new Date().toISOString()); } catch (e) { /* no storage: the next view waits again */ } };
  const apiBack = () => { try { localStorage.removeItem(DOWN_KEY); } catch (e) { /* nothing to forget */ } };
  // #271: the service was silent from 30.11 to 06.12.2026, and each first view of the outage (each view of the
  // Site check, which forgets the remembered failure) waited the 2.5 s out before the copy was even asked. So the
  // copy is now asked together with the service and paints when it has answered and the service has not within
  // HEAD_START: a service that answers within that time still paints once and ends the copy's requests. The
  // service's answer within its own wait repaints a strip that the copy painted first, with the data in hand (no
  // second ask), as the stream does when the service comes back; its list reaches the map at its next refresh.
  // A service that is merely slow is not remembered as down: only one that gave nothing in its whole wait is.
  const HEAD_START = 400;
  // (data, meta) from the service, or null when it gave nothing within its wait: no answer, a status that is not
  // ok, or a body the page cannot show
  async function askService() {
    // On the public host, try the Worker API first. Node tests have no location, and GitHub Pages
    // answers 404 here, so both keep asking the Azure service and then the copy.
    const onSite = typeof location !== "undefined" && /(^|\.)alerty\.klioba\.com$/.test(location.hostname);
    if (onSite) {
      try {
        const wr = await fetch("/api/v1/alerts", { cache: "no-store", signal: AbortSignal.timeout(2500) });
        if (wr.ok) {
          const j = await wr.json();
          if (j.meta && j.meta.checked_at && Array.isArray(j.alerts)) return [j, j.meta];
        }
      } catch (e) { /* Pages has no Worker route */ }
    }
    try {
      const r = await fetch(API + "/alerts", { cache: "no-store", signal: AbortSignal.timeout(2500) });
      if (r.ok) {
        const j = await r.json();
        if (j.meta && j.meta.checked_at && Array.isArray(j.alerts)) return [j, j.meta];
      }
    } catch (e) { /* fall back to Pages */ }
    return null;
  }
  // the copy, asked once more when it fails or stays silent: a dropped request is common, a dead copy is not
  async function askCopy(stop) {
    try { return await copy(stop); } catch (e) { return copy(stop); }
  }
  async function liveData() {
    if (apiDown()) return askCopy();
    const live = askService();
    const stop = new AbortController();
    const pages = askCopy(stop.signal).then((x) => ({ copy: x }), (e) => ({ error: e }));
    let fromCopy = false;
    live.then((x) => {
      if (!x) { apiFailed(); return; }
      stop.abort(); // the service answered first: the copy is not needed
      const el = $("#strip");
      if (fromCopy && el) { try { paintStrip(el, x[0], x[1]); } catch (e) { /* the copy's strip stays */ } }
    });
    const first = await Promise.race([
      live.then((x) => (x ? { live: x } : pages)), // the service's data, or else whatever the copy gave
      // the copy's data once the head start is over; a copy that failed by then waits for the service
      new Promise((done) => { setTimeout(done, HEAD_START); }).then(() => pages.then((c) => (c.copy ? c : live.then((x) => (x ? { live: x } : c))))),
    ]);
    fromCopy = !!first.copy;
    if (first.error) throw first.error;
    return first.live || first.copy;
  }

  // a new alert slides in at the bottom right and stays until closed
  function toast(d) {
    const a = d.alert;
    let box = $("#toasts");
    if (!box) { box = h("div", { id: "toasts", class: "toasts", "aria-live": "assertive" }); document.body.append(box); }
    const head = t(d.kind === "test" ? "toast.test" : d.kind === "update" ? "toast.update" : "toast.new");
    const msg = (a.updates && a.updates[0] && a.updates[0].message) || a.intro || "";
    const close = h("button", { type: "button", class: "x", "aria-label": t("toast.close") }, "×");
    const card = h("div", { class: "toast", role: "alert", "data-alert": a.id },
      swatch(a.category), h("div", {}, h("strong", { text: head + ": " + (CAT[a.category] || CAT.other) }),
        h("p", { lang: "pl", text: msg.slice(0, 280) }), h("a", { href: a.url, lang: "pl", text: a.title })), close);
    close.addEventListener("click", () => card.remove());
    box.prepend(card);
  }

  // Server-Sent Events from the live service: each new or updated alert arrives within seconds.
  // Pages listen to the "rcb:alert" event on document; test alerts show only with ?test in the URL.
  function live() {
    if (!window.EventSource || live.es) return;
    const es = live.es = new EventSource(API + "/events");
    es.addEventListener("open", () => { if (apiDown()) { apiBack(); strip(); } }); // the service answers again: ask it at once
    // The stream delivering an alert or a ping proves the service answers, so both forget a remembered failure
    // first: `open` fires once per connection, and with the stream already connected one dropped or slow /alerts
    // request would otherwise keep the strip on the copy, which lacks the new alert for up to 30 minutes.
    es.addEventListener("alert", (e) => {
      const d = JSON.parse(e.data);
      window.alertyLast = d;
      apiBack();
      if (d.kind === "test" && !TEST) { console.info("alerty-pl: test alert", d.alert.id); return; }
      toast(d);
      strip();
      document.dispatchEvent(new CustomEvent("rcb:alert", { detail: d }));
    });
    es.addEventListener("ping", (e) => {
      const d = JSON.parse(e.data);
      apiBack();
      const c = $("#strip .checked");
      if (c && d.checked_at) { c.textContent = t("strip.live") + " " + fmtTime(new Date(d.checked_at)); $("#strip").classList.remove("stale"); }
    });
  }

  function paintFreshness(iso) {
    if (!iso || typeof document.querySelectorAll !== "function") return;
    const shown = fmtFreshness(iso) || iso;
    for (const el of document.querySelectorAll("time[data-freshness]")) {
      el.setAttribute("datetime", iso);
      el.textContent = shown;
    }
  }

  // the status strip under the header: the same on every page. paintStrip() shows one answer (data, meta);
  // strip() asks for it, and shows the strip's error when neither the service nor the copy gives one
  function paintStrip(el, data, meta) {
    const active = data.alerts.filter((a) => a.status === "active" || a.status === "planned");
    const air = active.filter((a) => a.category === "air");
    const state = $(".state", el);
    let txt;
    if (air.length) {
      const vs = [...new Set(air.flatMap((a) => a.regions.voivodeships))];
      txt = t("strip.air", { where: vs.length ? t("reg.voiv", { list: vs.map((v) => VOIV[v] || v).join(", ") }) : t("strip.area") });
    } else {
      txt = t("strip.noAir");
    }
    if (state.textContent !== txt) state.textContent = txt; // role=status announces only a real change
    $(".others", el).textContent = air.length
      ? (active.length > air.length ? tn(active.length - air.length, "strip.andOthers") : "")
      : (active.length ? tn(active.length, "strip.others") : t("strip.noOthers"));
    const checked = new Date(meta.checked_at);
    const stale = Date.now() - checked > 45 * 60000;
    $(".checked", el).textContent = t(stale ? "strip.stale" : meta.live ? "strip.live" : "strip.checked") + " "
      + (meta.live && !stale ? fmtTime(checked) : fmtShort(checked));
    paintFreshness(meta.checked_at);
    el.classList.toggle("alarm", air.length > 0);
    el.classList.toggle("stale", stale);
    const warn = t("strip.titleAir") + " — ";
    document.title = (air.length ? warn : "") + (document.title.startsWith(warn) ? document.title.slice(warn.length) : document.title);
    return { data, meta, active };
  }
  async function strip() {
    const el = $("#strip");
    if (!el) return null;
    try {
      return paintStrip(el, ...(await liveData()));
    } catch (e) {
      $(".state", el).textContent = t("strip.error");
      $(".checked", el).textContent = e.message;
      el.classList.add("stale");
      return null;
    }
  }

  // the footer shows the site's version from the changelog
  const ver = $("#ver");
  if (ver) getJSON("data/changelog.json").then((d) => {
    const r = d.releases.find((x) => x.version);
    if (r) ver.textContent = t("foot.version", { v: r.version });
  }).catch(() => {});

  if ($("#strip")) live();

  // ---------- interface language (docs/i18n.js: the shared chrome in PL / EN / UK) ----------
  // /uk/ and /en/ in the path win (those pages are pre-rendered). Else ?lang=pl|en|uk for old links
  // until langRedirect() sends the visitor to the matching language path; else Polish: the root URLs
  // are the Polish pages, so a crawler or a visitor sees the language of the URL.
  // An unknown code is ignored. stored and prefs stay in the signature for the existing tests.
  const LANGS = ["pl", "en", "uk"], LANG_KEY = "alerty-lang";
  function pathLang(pathname) {
    const p = pathname || "";
    if (p === "/uk" || p.startsWith("/uk/")) return "uk";
    if (p === "/en" || p.startsWith("/en/")) return "en";
    return null;
  }
  function lang(search, stored, prefs) {
    const fromPath = pathLang(typeof location !== "undefined" ? location.pathname : "");
    if (fromPath) return fromPath;
    if (search === undefined) search = typeof location !== "undefined" ? location.search : "";
    const q = new URLSearchParams(search || "").get("lang");
    if (LANGS.includes(q)) return q;
    if (LANGS.includes(stored)) return stored;
    for (const p of prefs || []) { const c = String(p).toLowerCase().split("-")[0]; if (LANGS.includes(c)) return c; }
    return "pl";
  }
  // t("src", { name: "gov.pl" }) -> "źródło: gov.pl"; a text missing in the chosen language comes from Polish
  function t(key, params, code = lang()) {
    const dict = (typeof I18N === "undefined" ? null : I18N) || {};
    let s = (dict[code] && dict[code][key]) || (dict.pl && dict.pl[key]) || key;
    for (const [k, v] of Object.entries(params || {})) s = s.split("{" + k + "}").join(v);
    return s;
  }
  // a count in words: tn(3, "alerts") reads "alerts.one|few|many" by the plural rules of the language
  // (English has one and many; Ukrainian and Polish one, few and many), {n} is the number
  function tn(n, key, params, code = lang()) {
    let form = "many";
    try { form = new Intl.PluralRules(code).select(n); } catch (e) { /* old browser: many */ }
    if (form !== "one" && form !== "few") form = "many";
    return t(key + "." + form, Object.assign({ n }, params || {}), code);
  }
  // the Intl locale of the language: dates and numbers as the visitor reads them
  const loc = (code = lang()) => ({ pl: "pl-PL", en: "en-GB", uk: "uk-UA" })[code] || "pl-PL";
  for (const c of ["air", "drill", "water", "weather", "ordnance", "fire", "chemical", "other"]) CAT[c] = t("cat." + c);
  for (let m = 1; m <= 12; m++) MONTHS.push(t("month." + m));
  WARSAW = new Intl.DateTimeFormat(loc(), { timeZone: "Europe/Warsaw", day: "2-digit", month: "2-digit",
    year: "numeric", hour: "2-digit", minute: "2-digit" });
  // the matching URL of this page in another language: /uk/ and /en/ prefixes, query kept, lang= dropped
  function stripLangPath(pathname) {
    const p = pathname || "/";
    if (p === "/uk" || p === "/en") return "/";
    if (p.startsWith("/uk/") || p.startsWith("/en/")) return p.slice(3) || "/";
    return p;
  }
  function langPath(code, pathname) {
    let rest = stripLangPath(pathname);
    // blog posts stay Polish; the other languages open that language's blog index
    if (/^\/blog\/.+/.test(rest) && rest !== "/blog/" && rest !== "/blog") {
      if (code !== "pl") return "/" + code + "/blog/";
      return rest;
    }
    // 404.html is Polish only; the language switcher already sends EN/UK to that language's home
    if (rest === "/404.html" || rest === "/404") {
      return code === "pl" ? "/404.html" : "/" + code + "/";
    }
    if (code === "pl") return rest;
    if (rest === "/" || rest === "") return "/" + code + "/";
    return "/" + code + rest;
  }
  function langUrl(search, code, pathname) {
    const path = langPath(code, pathname !== undefined ? pathname
      : (typeof location !== "undefined" ? location.pathname : "/"));
    const parts = (search || "").replace(/^\?/, "").split("&").filter((p) => p && p.split("=")[0] !== "lang");
    return path + (parts.length ? "?" + parts.join("&") : "");
  }
  // Old ?lang= links: uk/en go to the matching /uk/ or /en/ page, pl only drops the param.
  // Other query keys and the hash stay. Same path: history.replaceState; another path: location.replace.
  function langTarget(loc) {
    loc = loc || (typeof location !== "undefined" ? location : null);
    if (!loc) return null;
    const q = new URLSearchParams(loc.search || "").get("lang");
    if (!LANGS.includes(q)) return null;
    return langUrl(loc.search, q, loc.pathname || "/") + (loc.hash || "");
  }
  function applyLangRedirect(loc) {
    loc = loc || (typeof location !== "undefined" ? location : null);
    const dest = langTarget(loc);
    if (!dest || !loc) return null;
    const here = (loc.pathname || "/") + (loc.search || "") + (loc.hash || "");
    if (dest === here) return null;
    const destPath = dest.split("#")[0].split("?")[0];
    if (destPath === (loc.pathname || "/") && typeof history !== "undefined"
        && typeof history.replaceState === "function") {
      history.replaceState(null, "", dest);
      return dest;
    }
    if (typeof loc.replace === "function") {
      loc.replace(dest);
      return dest;
    }
    return dest;
  }
  // the pages rewrite their URL after load (the period, the view, the place: history.replaceState fires no event), so
  // the href set on DOM ready goes stale: when a switcher link is followed, point it at the URL of the moment again
  function langClick(e) {
    const el = e && e.target;
    const a = el && typeof el.closest === "function" ? el.closest("a[data-lang]") : null;
    if (!a) return;
    const search = typeof location !== "undefined" ? location.search : "";
    const pathname = typeof location !== "undefined" ? location.pathname : "/";
    a.setAttribute("href", langUrl(search, a.dataset.lang, pathname));
  }
  // on DOM ready: the links of the switcher (the current one aria-current) and the click handler that keeps them
  // current; in another language also <html lang>, <title>, the text of every [data-i18n] element, the aria-label
  // of every [data-i18n-aria] one and the title of every [data-i18n-tip] one (the pages' HTML carries the Polish
  // text of each, tests/i18n.test.mjs compares them). A page that chose no language stays as it is.
  function applyI18n(doc = document) {
    if (typeof doc.querySelectorAll !== "function") return "pl";
    const search = typeof location !== "undefined" ? location.search : "";
    const code = lang();
    if (new URLSearchParams(search).get("lang") === code) { // the URL's choice becomes the kept one
      try { if (typeof localStorage !== "undefined") localStorage.setItem(LANG_KEY, code); } catch (e) { /* private mode */ }
    }
    const pathname = typeof location !== "undefined" ? location.pathname : "/";
    for (const a of doc.querySelectorAll("nav.langs a[data-lang]")) {
      a.setAttribute("href", langUrl(search, a.dataset.lang, pathname));
      if (a.dataset.lang === code) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
    }
    // click (also Enter and Ctrl+click) and auxclick (the middle button): the same listener twice is added once
    for (const nav of doc.querySelectorAll("nav.langs")) {
      if (typeof nav.addEventListener === "function") for (const type of ["click", "auxclick"]) nav.addEventListener(type, langClick);
    }
    if (code === "pl" && !pathLang(pathname)) return code;
    doc.documentElement.lang = code;
    const title = doc.querySelector("title[data-i18n-title]");
    if (title) doc.title = t(title.dataset.i18nTitle, null, code);
    for (const el of doc.querySelectorAll("[data-i18n]")) {
      const params = {};
      // data-i18n-param-name="src.gov" fills {name} with that key's text
      for (const [k, v] of Object.entries(el.dataset)) if (k.startsWith("i18nParam")) params[k.slice(9, 10).toLowerCase() + k.slice(10)] = t(v, null, code);
      el.textContent = t(el.dataset.i18n, params, code);
    }
    for (const el of doc.querySelectorAll("[data-i18n-aria]")) el.setAttribute("aria-label", t(el.dataset.i18nAria, null, code));
    for (const el of doc.querySelectorAll("[data-i18n-tip]")) el.title = t(el.dataset.i18nTip, null, code);
    return code;
  }

  // ---------- the incursions of the map page (docs/attacks.js; shared with tests/attacks.test.mjs) ----------
  // A confirmed case of events/incursions.json is played as missile and drone icons flying along approximate routes.
  // The geometry of a flight is counted in Web Mercator pixels of one zoom (the page projects at zoom 8: the heading
  // is as on screen and the speed the same at any zoom), so a page passes the projection and no map, no Leaflet and
  // no browser are needed here. These four lived in docs/attacks.js, where nothing ran them under node (dev-task #417).
  // routeTrack(path, project): path is [lat, lng] points and project(p) the point {x, y} of one of them in pixels,
  // with distanceTo() as Leaflet's Point has it. The result holds the points (pts), the length before each of them
  // (cum, 0 first) and the whole length (len; 1 for a route of one point, so that a share of it is never 0/0).
  function routeTrack(path, project) {
    const pts = path.map((p) => project(p));
    const cum = [0];
    for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + pts[i].distanceTo(pts[i - 1]));
    return { pts, cum, len: cum[cum.length - 1] || 1 };
  }
  // routeAt(t, f): the point p {x, y} of the route t at the share f of its length (0 the first point, 1 the last),
  // the leg i (the index of the point that ends it in t.pts) and k, the share of the way along that leg; deg is the
  // heading of the leg, clockwise from north as on screen (y is down): 0 north, 90 east.
  function routeAt(t, f) {
    const d = f * t.len;
    let i = 1;
    while (i < t.cum.length - 1 && t.cum[i] < d) i++;
    const a = t.pts[i - 1], b = t.pts[i] || a, seg = (t.cum[i] - t.cum[i - 1]) || 1;
    const k = Math.min(1, Math.max(0, (d - t.cum[i - 1]) / seg));
    const p = { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k };
    return { p, deg: Math.atan2(b.x - a.x, a.y - b.y) * 180 / Math.PI, i, k };
  }
  // routeShifted(path, off): the route in [lat, lng] moved off degrees to the left of its flight (a swarm on one
  // route shows several icons), off in ground degrees as a latitude is; each point takes the direction from the
  // point before it to the point after it, so the first and the last point move too. No shift gives the same path.
  function routeShifted(path, off) {
    if (!off) return path;
    return path.map((p, i) => {
      const a = path[Math.max(0, i - 1)], b = path[Math.min(path.length - 1, i + 1)];
      const dy = b[0] - a[0], dx = (b[1] - a[1]) * Math.cos(p[0] * Math.PI / 180), l = Math.hypot(dx, dy) || 1;
      return [p[0] + (dx / l) * off, p[1] - (dy / l) * off / Math.cos(p[0] * Math.PI / 180)];
    });
  }
  // raidOrigin(w, tr): the sentence of origin of a weapon w of a case, with the texts of the page (tr(key, params)
  // is RCB.t there). A rule of AGENTS.md: from is the country that launched it and via the country it only flew
  // over before Poland, so a Russian missile over Ukraine (from: Russia, via: Ukraine) reads «odpalona z Rosji,
  // przeleciała nad Ukrainą», never «z Ukrainy». from: Ukraine alone is Ukraine's own air defence (role:
  // air_defense, Przewodów 2022-11-15): «podczas rosyjskiego ataku», and no clause of a launch. A country without
  // a text of its own (tr() gives the key back), or no via at all, adds no clause; "" when there is nothing to say.
  function raidOrigin(w, tr) {
    if (w.role === "air_defense") return tr("map.raid.airDefense");
    const k = w.kind === "missile" ? "missile" : "drone", out = [];
    if (tr("map.raid.from." + w.from) !== "map.raid.from." + w.from) out.push(tr("map.raid.launched." + k, { from: tr("map.raid.from." + w.from) }));
    if (tr("map.raid.via." + w.via) !== "map.raid.via." + w.via) out.push(tr("map.raid.flew." + k, { via: tr("map.raid.via." + w.via) }));
    return out.join(", ");
  }

  // ---------- the changelog page (docs/changelog.js; shared with tests/common.test.mjs) ----------
  // The order of groups inside a release; every other Conventional Commit type goes under "other"
  // (chg.group.* in docs/i18n-changes.js).
  const CHANGE_GROUPS = ["breaking", "feat", "fix", "perf", "revert"];
  // bumpOf(version, prev): "major", "minor" or "patch" from a release's semver and the one before it;
  // "" for an unreleased entry or the first release (nothing before it).
  function bumpOf(version, prev) {
    if (!version || !prev) return "";
    const [a, b] = [version, prev].map((v) => v.split(".").map(Number));
    return a[0] !== b[0] ? "major" : a[1] !== b[1] ? "minor" : "patch";
  }
  // changeGroups(changes): the non-empty groups of a release in the page's order
  // (breaking, feat, fix, perf, revert, other), as [{ group, changes }], each with its changes in the
  // order they came; a change with c.breaking always goes into "breaking", whatever its type.
  function changeGroups(changes) {
    const by = {};
    for (const c of changes || []) {
      const g = c.breaking ? "breaking" : CHANGE_GROUPS.includes(c.type) ? c.type : "other";
      (by[g] = by[g] || []).push(c);
    }
    return [...CHANGE_GROUPS, "other"].filter((g) => by[g]).map((g) => ({ group: g, changes: by[g] }));
  }

  return { isISO, periodFromQuery, liveFromQuery, clampPeriod, baseFromQuery, BASES, span, overlapping, alertsOf, mapAlerts, historyPeriod, inPeriod, foldText, archiveMatches, historyLink, API, CAT, PRIORITY, VOIV, MONTHS, $, h, color, swatch, leaflet, canvasLayer, getJSON, sitePath,
    km, nearestPoints, routeTrack, routeAt, routeShifted, raidOrigin, warsawDay, analyticsPeriod, analyticsBins, hourBins, bumpOf, changeGroups,
    fmtISO, fmtDay, fmtShort, fmtTime, fmtStamp, fmtFreshness,
    hasTime, duration, regionText, names, plural, strip, live, LANGS, lang, t, tn, loc, langUrl, langTarget, applyLangRedirect, applyI18n,
    readView, viewURL, compareQuery, compareURL, compareBack, WALK_KM, shelterNavLinks, geocodeQuery, placeLabel };
})();

// Old ?lang= links leave the Polish URL: go to /uk/ or /en/ (or drop lang=pl) before the page scripts run.
(() => {
  if (typeof location === "undefined") return;
  RCB.applyLangRedirect();
})();

// docs/i18n.js (loaded before this file) brings the dictionaries; without them nothing is translated.
(() => {
  if (typeof document === "undefined" || typeof I18N === "undefined" || typeof document.querySelectorAll !== "function") return;
  const go = () => RCB.applyI18n();
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
})();

// The tab row scrolls sideways on a narrow phone (six tabs): show the current tab and fade the side with more tabs.
(() => {
  if (typeof document === "undefined") return;
  const go = () => {
    const nav = document.querySelector("nav.tabs");
    if (!nav) return;
    const flag = () => {
      const more = [];
      if (nav.scrollLeft > 2) more.push("l");
      if (nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 2) more.push("r");
      if (more.length) nav.dataset.more = more.join(" "); else delete nav.dataset.more;
    };
    const cur = nav.querySelector('[aria-current="page"]');
    if (cur && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = cur.offsetLeft - nav.offsetLeft - (nav.clientWidth - cur.offsetWidth) / 2;
    flag();
    nav.addEventListener("scroll", flag, { passive: true });
    addEventListener("resize", flag);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
})();
