import { breadcrumbLd, crumbs, mapBlock, schronyShell } from "./html.js";
import {
  SITE, WOJ_LOC, WOJ_SLUG, depthRoot, esc, fmtDate, fmtInt, kindLabel, kindPrefix,
  miejsca, nPunkty, ulice,
} from "./text.js";

function accessCounts(points) {
  let c = 0, d = 0, n = 0;
  for (const r of points) {
    if (r.access === "całodobowa") c += 1;
    else if (r.access === "określone godziny") d += 1;
    else n += 1;
  }
  return [c, d, n];
}

function pointLink(r) {
  const label = esc(r.display || r.addr);
  return r.url ? `<a href="${esc(r.url)}">${label}</a>` : label;
}

export function renderHub(hub) {
  const items = hub.woj.map((w) =>
    `<li><a href="/schrony/${w.slug}/">${esc(w.name)}</a> — ${fmtInt(w.n)}</li>`).join("");
  const cities = hub.top.map((c) =>
    `<li><a href="/schrony/${c.slug}/">${esc(c.name)}</a> — ${fmtInt(c.n)}</li>`).join("");
  const body =
    crumbs([["Alerty RCB", "/"], ["Schrony", ""]]) +
    "<h1>Punkty schronienia w Polsce</h1>" +
    `<p class="lead">Rejestr Państwowej Straży Pożarnej obejmuje ${nPunkty(hub.points)}. ` +
    "Poniżej województwa i największe miejscowości. " +
    'Interaktywna mapa całego kraju: <a href="/schrony.html">schrony na mapie</a>.</p>' +
    `<p class="meta-line">Stan danych: ${fmtDate(hub.data_date)}.</p>` +
    "<h2>Województwa</h2><ul>" + items + "</ul>" +
    "<h2>Największe miejscowości</h2><ul>" + cities + "</ul>" +
    '<p class="note">Rejestr PSP nie podaje rodzaju obiektu ani nie potwierdza, ' +
    "że wejście jest otwarte. To punkty schronienia / miejsca ochronne, niekoniecznie schrony.</p>";
  const ld = {
    "@context": "https://schema.org",
    "@graph": [
      breadcrumbLd([["Alerty RCB", SITE + "/"], ["Schrony", SITE + "/schrony/"]]),
      { "@type": "CollectionPage", name: "Punkty schronienia w Polsce", url: SITE + "/schrony/", inLanguage: "pl" },
    ],
  };
  return schronyShell({
    path: "/schrony/",
    title: "Punkty schronienia w Polsce — miasta i adresy | Alerty RCB",
    desc: `Punkty schronienia w Polsce według rejestru PSP: ${fmtInt(hub.points)} miejsc. ` +
      `Województwa, miasta i adresy. Stan na ${fmtDate(hub.data_date)}.`,
    canonical: SITE + "/schrony/",
    body, jsonld: ld, dataDate: hub.data_date,
  });
}

export function renderWoj(payload) {
  const lis = payload.places.map((p) =>
    `<li><a href="/schrony/${p.slug}/">${esc(p.name)}</a> — ${fmtInt(p.n)}</li>`).join("");
  const singles = payload.singles.map((s) =>
    `<li><a href="${esc(s.url)}">${esc(s.label)}</a> — ${esc(s.place)}</li>`).join("");
  let body =
    crumbs([["Alerty RCB", "/"], ["Schrony", "/schrony/"], [payload.woj, ""]]) +
    `<h1>Punkty schronienia w województwie ${esc(WOJ_LOC[payload.woj] || payload.woj)}</h1>` +
    `<p class="lead">W województwie ${esc(WOJ_LOC[payload.woj] || payload.woj)} rejestr PSP podaje ` +
    `${nPunkty(payload.n)} w ${fmtInt(payload.places_n)} miejscowościach.</p>` +
    `<p class="meta-line">Stan danych: ${fmtDate(payload.data_date)}.</p>` +
    '<h2>Miejscowości</h2><ul class="cols">' + lis + "</ul>";
  if (singles) body += "<h2>Miejscowości z jednym punktem</h2><ul>" + singles + "</ul>";
  const ld = {
    "@context": "https://schema.org",
    "@graph": [
      breadcrumbLd([
        ["Alerty RCB", SITE + "/"], ["Schrony", SITE + "/schrony/"],
        [payload.woj, `${SITE}/schrony/${payload.slug}/`],
      ]),
      { "@type": "CollectionPage", name: `Punkty schronienia — ${payload.woj}`,
        url: `${SITE}/schrony/${payload.slug}/`, inLanguage: "pl" },
    ],
  };
  return schronyShell({
    path: `/schrony/${payload.slug}/`,
    title: `Punkty schronienia: ${payload.woj} | Alerty RCB`,
    desc: `Punkty schronienia w województwie ${WOJ_LOC[payload.woj] || payload.woj}: ${fmtInt(payload.n)} miejsc. ` +
      `Stan na ${fmtDate(payload.data_date)}.`,
    canonical: `${SITE}/schrony/${payload.slug}/`,
    body, jsonld: ld, dataDate: payload.data_date,
  });
}

export function renderPlace(p) {
  const [c, d, req] = accessCounts(p.points);
  const share = p.woj_n ? (100 * p.n / p.woj_n) : 0;
  let intro =
    `${p.place}: rejestr PSP podaje ${nPunkty(p.n)}: ` +
    `${fmtInt(c)} całodobowych, ${fmtInt(d)} w określonych godzinach i ` +
    `${fmtInt(req)} na żądanie. Strony ulic obejmują ${ulice(p.streets.length)} ` +
    `z co najmniej dwoma punktami. To ${share.toFixed(1)}% punktów województwa ` +
    `${WOJ_LOC[p.woj] || p.woj}.`;
  if (p.districts.length) intro += " Punkty są też pogrupowane według dzielnic.";
  let distHtml = "";
  if (p.districts.length) {
    distHtml = "<h2>Dzielnice</h2><ul>" + p.districts.map((x) =>
      `<li><a href="/schrony/${p.slug}/dzielnica-${x.slug}/">${esc(x.name)}</a> — ${fmtInt(x.n)}</li>`
    ).join("") + "</ul>";
  }
  const streetHtml = p.streets.map((s) =>
    `<li><a href="/schrony/${p.slug}/${s.slug}/">${esc(kindLabel(s.kind))} ${esc(s.name)}</a> — ${fmtInt(s.n)}</li>`
  ).join("");
  const paged = new Set(p.points.filter((r) => r.paged).map((r) => r.id));
  const byLetter = new Map();
  for (const r of p.points) {
    if (paged.has(r.id)) continue;
    const letter = ((r.street || r.addr || "?")[0] || "?").toUpperCase();
    if (!byLetter.has(letter)) byLetter.set(letter, []);
    byLetter.get(letter).push(r);
  }
  const letters = [...byLetter.keys()].sort();
  const singles = letters.map((letter) => {
    const links = byLetter.get(letter).map(pointLink).join(", ");
    return `<p><strong>${esc(letter)}</strong> ${links}</p>`;
  }).join("");
  const rowsHtml = p.points.map((r) =>
    "<tr>" + `<td>${pointLink(r)}</td>` + `<td>${esc(r.access)}</td>` + `<td>${esc(r.district)}</td>` + "</tr>"
  ).join("");
  const neighbors = (p.neighbors || []).map((n) =>
    `<li><a href="${esc(n.href)}">${esc(n.name)}</a></li>`).join("");
  const path = `/schrony/${p.slug}/`;
  const root = depthRoot(path);
  const body =
    crumbs([
      ["Alerty RCB", "/"], ["Schrony", "/schrony/"],
      [p.woj, `/schrony/${WOJ_SLUG[p.woj]}/`], [p.place, ""],
    ]) +
    `<h1>Schrony i punkty schronienia – ${esc(p.place)}</h1>` +
    `<p class="lead">${esc(intro)}</p>` +
    `<p class="meta-line">Stan danych: ${fmtDate(p.data_date)}. ` +
    `<a href="/schrony.html?lat=${p.lat.toFixed(5)}&lon=${p.lon.toFixed(5)}">Mapa schronów</a> · ` +
    '<a href="/">mapa alertów</a></p>' +
    mapBlock(root, p.lat, p.lon, 12, "points.json", p.place) +
    distHtml +
    '<h2>Ulice</h2><ul class="cols">' + streetHtml + "</ul>" +
    (singles ? "<h2>Pozostałe adresy</h2>" + singles : "") +
    "<h2>Lista punktów</h2><table><thead><tr><th>Adres</th><th>Dostępność</th>" +
    "<th>Dzielnica</th></tr></thead><tbody>" + rowsHtml + "</tbody></table>" +
    "<h2>Jak korzystać</h2><p>Punkt schronienia to miejsce ochronne z rejestru PSP. " +
    'Oficjalna mapa: <a href="https://gdziesieukryc.pl">gdziesieukryc.pl</a>. ' +
    "Rejestr nie podaje rodzaju obiektu ani nie potwierdza, że wejście jest otwarte.</p>" +
    (neighbors ? "<h2>Sąsiednie miejscowości</h2><ul>" + neighbors + "</ul>" : "");
  const itemList = p.streets.map((s, i) => ({
    "@type": "ListItem", position: i + 1,
    url: `${SITE}/schrony/${p.slug}/${s.slug}/`, name: s.name,
  }));
  const ld = {
    "@context": "https://schema.org",
    "@graph": [
      breadcrumbLd([
        ["Alerty RCB", SITE + "/"], ["Schrony", SITE + "/schrony/"],
        [p.woj, `${SITE}/schrony/${WOJ_SLUG[p.woj]}/`],
        [p.place, `${SITE}/schrony/${p.slug}/`],
      ]),
      { "@type": "CollectionPage", name: `Punkty schronienia – ${p.place}`,
        url: `${SITE}/schrony/${p.slug}/`, inLanguage: "pl" },
      { "@type": "ItemList", itemListElement: itemList.slice(0, 100) },
    ],
  };
  return schronyShell({
    path,
    title: `Schrony – ${p.place}: ${nPunkty(p.n)}, adresy i mapa | Alerty RCB`,
    desc: `Punkty schronienia – ${p.place}, rejestr PSP: ${miejsca(p.n)}, w tym ` +
      `${fmtInt(c)} całodobowych. Lista ulic z adresami, mapa i najbliższe punkty. ` +
      `Stan na ${fmtDate(p.data_date)}.`,
    canonical: SITE + path, body, jsonld: ld, dataDate: p.data_date,
  });
}

export function renderDistrict(d) {
  const counts = d.access || [0, 0, d.n];
  const streetHtml = d.streets.map((s) =>
    `<li><a href="/schrony/${d.place_slug}/${s.slug}/">${esc(kindLabel(s.kind))} ${esc(s.name)}</a> — ${fmtInt(s.n)}</li>`
  ).join("");
  const others = d.others.map((r) => `<li>${pointLink(r)} — ${esc(r.access)}</li>`).join("");
  const neigh = (d.neighbors || []).map((name) =>
    `<li><a href="/schrony/${d.place_slug}/dzielnica-${slugifyName(name)}/">${esc(name)}</a></li>`
  ).join("");
  const path = `/schrony/${d.place_slug}/dzielnica-${d.slug}/`;
  const root = depthRoot(path);
  const intro =
    `Dzielnica ${d.name}, ${d.place}: rejestr PSP podaje ${nPunkty(d.n)}: ` +
    `${fmtInt(counts[0])} całodobowych, ${fmtInt(counts[1])} w określonych godzinach i ` +
    `${fmtInt(counts[2])} na żądanie.`;
  const body =
    crumbs([
      ["Alerty RCB", "/"], ["Schrony", "/schrony/"],
      [d.woj, `/schrony/${WOJ_SLUG[d.woj]}/`],
      [d.place, `/schrony/${d.place_slug}/`], [d.name, ""],
    ]) +
    `<h1>Punkty schronienia: ${esc(d.name)}, ${esc(d.place)}</h1>` +
    `<p class="lead">${esc(intro)}</p>` +
    `<p class="meta-line">Stan danych: ${fmtDate(d.data_date)}.</p>` +
    mapBlock(root, d.lat, d.lon, 13, "points.json", d.name) +
    "<h2>Ulice</h2><ul>" + streetHtml + "</ul>" +
    (others ? "<h2>Pozostałe adresy</h2><ul>" + others + "</ul>" : "") +
    (neigh ? "<h2>Sąsiednie dzielnice</h2><ul>" + neigh + "</ul>" : "");
  const ld = {
    "@context": "https://schema.org",
    "@graph": [
      breadcrumbLd([
        ["Alerty RCB", SITE + "/"], ["Schrony", SITE + "/schrony/"],
        [d.place, `${SITE}/schrony/${d.place_slug}/`],
        [d.name, SITE + path],
      ]),
      { "@type": "CollectionPage", name: `${d.name}, ${d.place}`, url: SITE + path, inLanguage: "pl" },
    ],
  };
  return schronyShell({
    path,
    title: `Schrony – ${d.place}-${d.name}: ${nPunkty(d.n)} | Alerty RCB`,
    desc: `Punkty schronienia – ${d.place}-${d.name}: ${miejsca(d.n)}. Stan na ${fmtDate(d.data_date)}.`,
    canonical: SITE + path, body, jsonld: ld, dataDate: d.data_date,
  });
}

function slugifyName(name) {
  return String(name || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
    .replace(/ł/g, "l").replace(/Ł/g, "L").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "x";
}

export function renderStreet(s) {
  const [c, d, req] = accessCounts(s.points);
  const numbers = s.points.map((r) => r.number).filter(Boolean).join(", ") || "bez numerów";
  const items = s.points.map((r) => `<li>${pointLink(r)} — ${esc(r.access)}</li>`).join("");
  const neigh = (s.neighbors || []).map((o) =>
    `<li><a href="/schrony/${s.place_slug}/${o.slug}/">${esc(kindLabel(o.kind))} ${esc(o.street)}</a></li>`
  ).join("");
  const nearBits = (s.near3 || []).map((o) =>
    `<a href="/schrony/${s.place_slug}/${o.slug}/">${esc(kindLabel(o.kind))} ${esc(o.street)}</a> (${o.dist} m)`
  );
  const districtCities = new Set(["Warszawa", "Łódź", "Poznań", "Kraków"]);
  const context =
    `Na tej ulicy: ${nPunkty(s.n)}. ` +
    (nearBits.length ? `Najbliższe ulice z punktami: ${nearBits.join(", ")}. ` : "") +
    (s.districts.length && districtCities.has(s.place)
      ? "Dzielnica: " + s.districts.map((name) =>
        `<a href="/schrony/${s.place_slug}/dzielnica-${slugifyName(name)}/">${esc(name)}</a>`).join(", ") + ". "
      : "") +
    `<a href="/schrony/${s.place_slug}/">Wszystkie punkty – ${esc(s.place)}</a>.`;
  const intro =
    `Przy ${kindLabel(s.kind)} ${s.street}, ${s.place}, rejestr PSP podaje ${nPunkty(s.n)} ` +
    `(numery: ${numbers}). Całodobowych: ${fmtInt(c)}, ` +
    `w określonych godzinach: ${fmtInt(d)}, na żądanie: ${fmtInt(req)}.`;
  const path = `/schrony/${s.place_slug}/${s.slug}/`;
  const root = depthRoot(path);
  const body =
    crumbs([
      ["Alerty RCB", "/"], ["Schrony", "/schrony/"],
      [s.woj, `/schrony/${WOJ_SLUG[s.woj]}/`],
      [s.place, `/schrony/${s.place_slug}/`], [`${kindLabel(s.kind)} ${s.street}`, ""],
    ]) +
    `<h1>Punkty schronienia: ${esc(kindLabel(s.kind))} ${esc(s.street)}, ${esc(s.place)}</h1>` +
    `<p class="lead">${esc(intro)}</p>` +
    `<p class="lead">${context}</p>` +
    `<p class="meta-line">Stan danych: ${fmtDate(s.data_date)}.</p>` +
    mapBlock(root, s.lat, s.lon, 15, "points.json", s.street) +
    "<h2>Punkty na ulicy</h2><ul>" + items + "</ul>" +
    (neigh ? "<h2>Sąsiednie ulice</h2><ul>" + neigh + "</ul>" : "");
  const ld = {
    "@context": "https://schema.org",
    "@graph": [
      breadcrumbLd([
        ["Alerty RCB", SITE + "/"], ["Schrony", SITE + "/schrony/"],
        [s.place, `${SITE}/schrony/${s.place_slug}/`],
        [s.street, SITE + path],
      ]),
      { "@type": "ItemList", itemListElement: s.points.map((r, i) => ({
        "@type": "ListItem", position: i + 1, url: SITE + r.url, name: r.addr,
      })) },
    ],
  };
  return schronyShell({
    path,
    title: `Schrony przy ${kindLabel(s.kind)} ${s.street}, ${s.place}: ${nPunkty(s.n)}`,
    desc: `Punkty schronienia przy ${kindLabel(s.kind)} ${s.street}, ${s.place}: ${miejsca(s.n)}. ` +
      `Stan na ${fmtDate(s.data_date)}.`,
    canonical: SITE + path, body, jsonld: ld, dataDate: s.data_date,
  });
}

export function renderPoint(r) {
  const path = r.url;
  const root = depthRoot(path);
  const nearHtml = (r.near || []).map((p) =>
    `<li><a href="${esc(p.url)}">${esc(p.addr)}</a> — ${p.dist} m</li>`).join("");
  let streetLink = "";
  if (r.street_page) {
    streetLink =
      `<a href="/schrony/${r.place_slug}/${kindPrefix(r.kind)}-${slugifyName(r.street)}/">` +
      `${esc(kindLabel(r.kind))} ${esc(r.street)}</a>`;
  }
  let distLink = "";
  const districtCities = new Set(["Warszawa", "Łódź", "Poznań", "Kraków"]);
  if (r.district && districtCities.has(r.place)) {
    distLink = `<a href="/schrony/${r.place_slug}/dzielnica-${slugifyName(r.district)}/">${esc(r.district)}</a>`;
  }
  const up = [];
  if (streetLink) up.push(streetLink);
  if (distLink) up.push(distLink);
  if (r.place_ok) up.push(`<a href="/schrony/${r.place_slug}/">${esc(r.place)}</a>`);
  up.push(`<a href="/schrony/${WOJ_SLUG[r.woj]}/">${esc(r.woj)}</a>`);
  let dup = "";
  let titleExtra = "";
  if (!r.indexed) {
    dup = `<p class="note">Ten sam adres ma kilka wpisów w rejestrze. Strona kanoniczna: <a href="${esc(r.canonical)}">${esc(r.canonical)}</a>.</p>`;
  } else if (r.dup_addr) {
    titleExtra = ` (nr ID ${r.id8})`;
  }
  const crumbItems = [["Alerty RCB", "/"], ["Schrony", "/schrony/"], [r.woj, `/schrony/${WOJ_SLUG[r.woj]}/`]];
  if (r.place_ok) crumbItems.push([r.place, `/schrony/${r.place_slug}/`]);
  else crumbItems.push([r.place, ""]);
  if (r.place_ok) crumbItems.push([r.addr, ""]);
  const body =
    crumbs(crumbItems) +
    `<h1>Punkt schronienia: ${esc(r.display)}</h1>` +
    `<p class="lead">Miejsce ochronne – ${esc(r.place)}, ${esc(r.woj)}. ` +
    `Dostępność według rejestru: ${esc(r.access)}.</p>` +
    dup +
    "<table><tbody>" +
    `<tr><th>Adres</th><td>${esc(r.addr)}</td></tr>` +
    `<tr><th>Miejscowość</th><td>${esc(r.place)}</td></tr>` +
    (r.district ? `<tr><th>Dzielnica</th><td>${esc(r.district)}</td></tr>` : "") +
    `<tr><th>Gmina</th><td>${esc(r.gmina || "—")}</td></tr>` +
    `<tr><th>Powiat</th><td>${esc(r.powiat)}</td></tr>` +
    `<tr><th>Województwo</th><td>${esc(r.woj)}</td></tr>` +
    `<tr><th>Dostępność</th><td>${esc(r.access)}</td></tr>` +
    `<tr><th>Współrzędne</th><td>${r.lat.toFixed(5)}, ${r.lon.toFixed(5)}</td></tr>` +
    `<tr><th>ID punktu</th><td>${esc(r.id)}</td></tr>` +
    `<tr><th>Stan danych</th><td>${fmtDate(r.data_date)}</td></tr>` +
    "</tbody></table>" +
    mapBlock(root, r.lat, r.lon, 16, "", r.addr) +
    (nearHtml ? "<h2>Najbliższe punkty schronienia</h2><ul>" + nearHtml + "</ul>" : "") +
    "<p>W górę: " + up.join(" · ") + "</p>" +
    `<p><a href="/schrony.html?lat=${r.lat.toFixed(5)}&lon=${r.lon.toFixed(5)}">Mapa schronów w tej okolicy</a>` +
    ' · <a href="/">mapa alertów RCB</a></p>' +
    '<p class="note">Rejestr PSP nie podaje rodzaju obiektu ani nie potwierdza, że wejście jest otwarte.</p>';
  const canon = SITE + r.canonical;
  const robots = r.indexed ? "index,follow" : "noindex,follow";
  const ld = {
    "@context": "https://schema.org",
    "@graph": [
      breadcrumbLd([
        ["Alerty RCB", SITE + "/"], ["Schrony", SITE + "/schrony/"],
        [r.place, r.place_ok ? `${SITE}/schrony/${r.place_slug}/` : SITE + r.url],
        [r.addr, SITE + r.url],
      ]),
      {
        "@type": "CivicStructure", name: `Punkt schronienia: ${r.display}`,
        identifier: r.id,
        address: {
          "@type": "PostalAddress", streetAddress: r.addr,
          addressLocality: r.place, addressRegion: r.woj, addressCountry: "PL",
        },
        geo: { "@type": "GeoCoordinates", latitude: r.lat, longitude: r.lon },
      },
    ],
  };
  return schronyShell({
    path, title: `Punkt schronienia: ${r.display}${titleExtra} | Alerty RCB`,
    desc: `Punkt schronienia ${r.display}, ${r.place}. Dostępność: ${r.access}. ` +
      `ID ${r.id}. Stan na ${fmtDate(r.data_date)}.`,
    canonical: canon, body, jsonld: ld, robots, dataDate: r.data_date,
  });
}
