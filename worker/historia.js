import { breadcrumbLd, crumbs, historiaShell } from "./html.js";
import { SITE, WOJ, WOJ_SLUG, esc, komunikaty } from "./text.js";

const MONTHS = ["", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
  "lipca", "sierpnia", "września", "października", "listopada", "grudnia"];
const MONTHS_NOM = ["", "styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec",
  "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień"];
const TYPE_META = {
  pogoda: ["pogoda", "Alerty pogodowe RCB"],
  smog: ["smog", "Alert RCB smog"],
  powodz: ["powódź", "Alert RCB powódź"],
  "zagrozenie-z-powietrza": ["zagrożenie z powietrza", "Alert RCB: zagrożenie z powietrza"],
  cwiczenia: ["ćwiczenia", "Alert RCB: ćwiczenia"],
  woda: ["woda", "Alert RCB: woda"],
  pozar: ["pożar", "Alert RCB: pożar"],
  niewybuchy: ["niewybuchy", "Alert RCB: niewybuchy"],
  inne: ["inne", "Inne alerty RCB"],
};

function plDay(iso) {
  const [y, m, d] = iso.split("-");
  return `${Number(d)} ${MONTHS[Number(m)]} ${y}`;
}

function monthNom(month) {
  const [y, m] = month.split("-");
  return `${MONTHS_NOM[Number(m)]} ${y}`;
}

function alertBlock(a) {
  const t = a.ptype;
  const started = a.started_at || "";
  let time = "";
  if (started.includes("T") && !started.endsWith("T00:00:00+01:00") && !started.includes("T00:00:00")) {
    time = started.slice(11, 16);
  }
  const regions = (a.voivodeships || []).join(", ") || (a.whole ? "cała Polska" : "");
  const powiaty = (a.powiaty || []).join(", ");
  const status = (a.status === "ended" || a.status === "expired") ? "zakończony" : (a.status || "");
  return (
    '<article class="alert">' +
    `<h2>${esc(a.title || "Alert RCB")}</h2>` +
    `<p class="meta-line">${esc((TYPE_META[t] || [t, t])[0])}` +
    `${time ? " · " + time : ""} · ${esc(status)}</p>` +
    `<p>${esc(a.message || "")}</p>` +
    `<p>Województwa: ${esc(regions) || "—"}` +
    `${powiaty ? " · powiaty: " + esc(powiaty) : ""}</p>` +
    `<p><a href="${esc(a.url || "https://www.gov.pl/web/rcb/komunikaty")}">Oryginał na gov.pl</a></p>` +
    "</article>"
  );
}

function indexAlerts(rows) {
  const alerts = rows.map((r) => {
    const a = typeof r.payload === "string" ? JSON.parse(r.payload) : r.payload;
    a.date = a.date || r.date;
    a.ptype = a.ptype || r.ptype;
    a.voivodeships = a.voivodeships || JSON.parse(r.voivodeships || "[]");
    a.powiaty = a.powiaty || JSON.parse(r.powiaty || "[]");
    const w = a.whole;
    a.whole = Array.isArray(w) ? w.length > 0 : !!(w || r.whole);
    return a;
  }).filter((a) => a.date);
  alerts.sort((x, y) => (x.date + (x.started_at || "") + (x.id || "")).localeCompare(
    y.date + (y.started_at || "") + (y.id || "")));
  return alerts;
}

function monthCalendar(year, month, dayset) {
  // Monday-first, matching calendar.Calendar(0)
  const first = new Date(Date.UTC(year, month - 1, 1));
  let wd = first.getUTCDay(); // 0 Sun
  wd = wd === 0 ? 6 : wd - 1;
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const cells = [];
  for (let i = 0; i < wd; i++) cells.push('<span class="off"></span>');
  const mm = String(month).padStart(2, "0");
  for (let dd = 1; dd <= last; dd++) {
    if (dayset.has(dd)) {
      const iso = `${year}-${mm}-${String(dd).padStart(2, "0")}`;
      cells.push(`<a href="/historia/${iso}/">${dd}</a>`);
    } else {
      cells.push(`<span class="off">${dd}</span>`);
    }
  }
  while (cells.length % 7) cells.push('<span class="off"></span>');
  return cells.join("");
}

export function renderHistoria(path, rows) {
  const alerts = indexAlerts(rows);
  const byDay = new Map();
  for (const a of alerts) {
    if (!byDay.has(a.date)) byDay.set(a.date, []);
    byDay.get(a.date).push(a);
  }
  const days = [...byDay.keys()].sort();
  const months = [...new Set(days.map((d) => d.slice(0, 7)))].sort();
  const years = [...new Set(days.map((d) => d.slice(0, 4)))].sort();
  const parts = path.replace(/^\/|\/$/g, "").split("/").filter(Boolean);
  if (parts[0] !== "historia") return null;

  if (parts.length === 2 && /^\d{4}$/.test(parts[1])) {
    const year = parts[1];
    if (!years.includes(year)) return null;
    const ms = months.filter((m) => m.startsWith(year));
    const n = days.filter((d) => d.startsWith(year)).reduce((s, d) => s + byDay.get(d).length, 0);
    const lis = ms.map((m) =>
      `<li><a href="/historia/${m.slice(0, 4)}/${m.slice(5)}/">${MONTHS_NOM[Number(m.slice(5))]} ${m.slice(0, 4)}</a></li>`
    ).join("");
    const p = `/historia/${year}/`;
    const body =
      crumbs([["Alerty RCB", "/"], ["Historia", "/historia.html"], [year, ""]]) +
      `<h1>Alerty RCB w ${year} roku</h1>` +
      `<p class="lead">W ${year} roku archiwum obejmuje ${komunikaty(n)} w ${ms.length} miesiącach z alertami.</p>` +
      `<ul>${lis}</ul>`;
    const ld = { "@context": "https://schema.org", "@graph": [
      breadcrumbLd([["Alerty RCB", SITE + "/"], ["Historia", SITE + "/historia.html"], [year, SITE + p]]),
      { "@type": "CollectionPage", name: `Alerty RCB ${year}`, url: SITE + p, inLanguage: "pl" },
    ] };
    return historiaShell({
      path: p, title: `Alerty RCB ${year}: ${komunikaty(n)} | Alerty RCB`,
      desc: `Historia alertów RCB z ${year} roku: ${komunikaty(n)}, miesiące i dni z alertami.`,
      body, jsonld: ld,
    });
  }

  if (parts.length === 3 && /^\d{4}$/.test(parts[1]) && /^\d{2}$/.test(parts[2])) {
    const month = `${parts[1]}-${parts[2]}`;
    if (!months.includes(month)) return null;
    const ds = days.filter((d) => d.startsWith(month));
    const recs = ds.flatMap((d) => byDay.get(d));
    const dayset = new Set(ds.map((d) => Number(d.slice(8))));
    const types = new Map();
    for (const a of recs) types.set(a.ptype, (types.get(a.ptype) || 0) + 1);
    const typeLis = [...types.entries()].sort((a, b) => a[0].localeCompare(b[0]))
      .filter(([t]) => TYPE_META[t])
      .map(([t, n]) => `<li><a href="/historia/${t}/">${esc(TYPE_META[t][0])}</a> — ${n}</li>`).join("");
    const items = recs.map((a) =>
      `<li><a href="/historia/${a.date}/">${esc(a.title || "")}</a></li>`).join("");
    const p = `/historia/${parts[1]}/${parts[2]}/`;
    const body =
      crumbs([["Alerty RCB", "/"], ["Historia", "/historia.html"],
        [parts[1], `/historia/${parts[1]}/`], [MONTHS_NOM[Number(parts[2])], ""]]) +
      `<h1>Alerty RCB – ${MONTHS_NOM[Number(parts[2])]} ${parts[1]}</h1>` +
      `<p class="lead">W tym miesiącu: ${komunikaty(recs.length)} w ${ds.length} dniach. ` +
      "Dni bez alertów nie mają własnej strony.</p>" +
      `<div class="cal">${monthCalendar(Number(parts[1]), Number(parts[2]), dayset)}</div>` +
      "<h2>Rodzaje</h2><ul>" + typeLis + "</ul>" +
      "<h2>Komunikaty</h2><ul>" + items + "</ul>";
    const ld = { "@context": "https://schema.org", "@graph": [
      breadcrumbLd([["Alerty RCB", SITE + "/"], ["Historia", SITE + "/historia.html"], [month, SITE + p]]),
      { "@type": "ItemList", itemListElement: ds.map((d, i) => ({
        "@type": "ListItem", position: i + 1, url: `${SITE}/historia/${d}/`, name: d,
      })) },
    ] };
    return historiaShell({
      path: p, title: `Alerty RCB ${MONTHS_NOM[Number(parts[2])]} ${parts[1]}: ${komunikaty(recs.length)}`,
      desc: `Alerty RCB w miesiącu ${MONTHS_NOM[Number(parts[2])]} ${parts[1]}: ${komunikaty(recs.length)} i kalendarz dni z alertami.`,
      body, jsonld: ld,
    });
  }

  if (parts.length === 2 && /^\d{4}-\d{2}-\d{2}$/.test(parts[1])) {
    const day = parts[1];
    if (!byDay.has(day)) return null;
    const recs = byDay.get(day);
    const i = days.indexOf(day);
    const prev = i > 0 ? days[i - 1] : "";
    const next = i + 1 < days.length ? days[i + 1] : "";
    const types = [...new Set(recs.map((a) => a.ptype))].sort();
    const voivs = [...new Set(recs.flatMap((a) => a.voivodeships || []))].sort();
    const nav = [];
    if (prev) nav.push(`<a href="/historia/${prev}/">← ${plDay(prev)}</a>`);
    nav.push(`<a href="/historia/${day.slice(0, 4)}/${day.slice(5, 7)}/">miesiąc</a>`);
    if (next) nav.push(`<a href="/historia/${next}/">${plDay(next)} →</a>`);
    const typeLinks = types.map((t) => (types.length >= 2
      ? `<a href="/historia/${t}/${day}/">${esc((TYPE_META[t] || [t, t])[0])}</a>`
      : `<a href="/historia/${t}/">${esc((TYPE_META[t] || [t, t])[0])}</a>`));
    const wojLinks = voivs.filter((v) => WOJ_SLUG[v]).map((v) =>
      `<a href="/historia/wojewodztwo/${WOJ_SLUG[v]}/">${esc(v)}</a>`).join(" · ");
    const p = `/historia/${day}/`;
    const body =
      crumbs([["Alerty RCB", "/"], ["Historia", "/historia.html"],
        [day.slice(0, 4), `/historia/${day.slice(0, 4)}/`],
        [MONTHS_NOM[Number(day.slice(5, 7))], `/historia/${day.slice(0, 4)}/${day.slice(5, 7)}/`],
        [plDay(day), ""]]) +
      `<h1>Alerty RCB – ${esc(plDay(day))}</h1>` +
      `<p class="lead">${komunikaty(recs.length)} tego dnia.</p>` +
      "<p>" + nav.join(" · ") + "</p>" +
      "<p>Rodzaje: " + typeLinks.join(" · ") + "</p>" +
      (wojLinks ? `<p>Województwa: ${wojLinks}</p>` : "") +
      recs.map(alertBlock).join("");
    const ld = { "@context": "https://schema.org", "@graph": [
      breadcrumbLd([["Alerty RCB", SITE + "/"], ["Historia", SITE + "/historia.html"], [plDay(day), SITE + p]]),
      { "@type": "ItemList", itemListElement: recs.map((a, idx) => ({
        "@type": "ListItem", position: idx + 1, name: a.title || "", url: a.url || "",
      })) },
    ] };
    return historiaShell({
      path: p,
      title: `Alerty RCB ${plDay(day)}: ${komunikaty(recs.length)}, treść i regiony`,
      desc: `Alerty RCB z ${plDay(day)}: ${komunikaty(recs.length)}, treść, regiony i odnośniki do gov.pl.`,
      body, jsonld: ld,
    });
  }

  if (parts.length === 3 && TYPE_META[parts[1]] && /^\d{4}-\d{2}-\d{2}$/.test(parts[2])) {
    const t = parts[1], day = parts[2];
    const recs = (byDay.get(day) || []).filter((a) => a.ptype === t);
    if (recs.length < 1) return null;
    const types = new Set((byDay.get(day) || []).map((a) => a.ptype));
    if (types.size < 2) return null;
    const p = `/historia/${t}/${day}/`;
    const body =
      crumbs([["Alerty RCB", "/"], ["Historia", "/historia.html"],
        [TYPE_META[t][0], `/historia/${t}/`], [plDay(day), ""]]) +
      `<h1>${esc(TYPE_META[t][1])} – ${esc(plDay(day))}</h1>` +
      `<p class="lead">${komunikaty(recs.length)} tego rodzaju ${esc(plDay(day))}. ` +
      `<a href="/historia/${day}/">Wszystkie alerty tego dnia</a>.</p>` +
      recs.map(alertBlock).join("");
    const ld = { "@context": "https://schema.org", "@graph": [
      breadcrumbLd([["Alerty RCB", SITE + "/"], ["Historia", SITE + "/historia.html"],
        [TYPE_META[t][0], `${SITE}/historia/${t}/`], [day, SITE + p]]),
    ] };
    return historiaShell({
      path: p, title: `${TYPE_META[t][1]} ${plDay(day)}: ${komunikaty(recs.length)}`,
      desc: `${TYPE_META[t][1]} z ${plDay(day)}: ${komunikaty(recs.length)} RCB.`,
      body, jsonld: ld,
    });
  }

  if (parts.length === 2 && TYPE_META[parts[1]]) {
    const t = parts[1];
    const recs = alerts.filter((a) => a.ptype === t);
    if (t !== "inne" && recs.length < 3) return null;
    const byDate = [...recs].sort((a, b) => b.date.localeCompare(a.date));
    const byM = new Map();
    for (const a of recs) {
      const m = a.date.slice(0, 7);
      if (!byM.has(m)) byM.set(m, []);
      byM.get(m).push(a);
    }
    const monthLis = [...byM.keys()].sort().reverse().map((m) => {
      const n = byM.get(m).length;
      if (n >= 2) return `<li><a href="/historia/${t}/${m}/">${m}</a> — ${n}</li>`;
      const a = byM.get(m)[0];
      return `<li><a href="/historia/${a.date}/">${m}</a> — ${esc(a.title || "")}</li>`;
    }).join("");
    const latest = byDate.slice(0, 30).map((a) =>
      `<li><a href="/historia/${a.date}/">${esc(a.title || "")}</a> (${a.date})</li>`).join("");
    const extra = t === "smog"
      ? '<p>Wyjaśnienie alertu smogowego: <a href="/blog/alert-rcb-smog/">Alert RCB smog</a>.</p>' : "";
    const p = `/historia/${t}/`;
    const body =
      crumbs([["Alerty RCB", "/"], ["Historia", "/historia.html"], [TYPE_META[t][0], ""]]) +
      `<h1>${esc(TYPE_META[t][1])}</h1>` +
      `<p class="lead">Archiwum: ${komunikaty(recs.length)} tego rodzaju od 2021 roku.</p>` +
      extra +
      "<h2>Miesiące</h2><ul>" + monthLis + "</ul>" +
      "<h2>Ostatnie alerty</h2><ul>" + latest + "</ul>";
    const ld = { "@context": "https://schema.org", "@graph": [
      breadcrumbLd([["Alerty RCB", SITE + "/"], ["Historia", SITE + "/historia.html"], [TYPE_META[t][0], SITE + p]]),
      { "@type": "ItemList", itemListElement: byDate.slice(0, 50).map((a, i) => ({
        "@type": "ListItem", position: i + 1, name: a.title || "", url: `${SITE}/historia/${a.date}/`,
      })) },
    ] };
    return historiaShell({
      path: p, title: `${TYPE_META[t][1]} – historia alertów: ${komunikaty(recs.length)} od 2021`,
      desc: `${TYPE_META[t][1]}: ${komunikaty(recs.length)} RCB od 2021 roku, według miesięcy.`,
      body, jsonld: ld,
    });
  }

  if (parts.length === 3 && TYPE_META[parts[1]] && /^\d{4}-\d{2}$/.test(parts[2])) {
    const t = parts[1], month = parts[2];
    const recs = alerts.filter((a) => a.ptype === t && a.date.startsWith(month));
    if (recs.length < 2) return null;
    const label = monthNom(month);
    const year = month.slice(0, 4);
    const typeYear = alerts.filter((a) => a.ptype === t && a.date.startsWith(year));
    const monthsWith = new Set(typeYear.map((a) => a.date.slice(0, 7)));
    const avg = monthsWith.size ? typeYear.length / monthsWith.size : 0;
    const regions = [...new Set(recs.flatMap((a) => a.voivodeships || []))].sort();
    const ds = [...new Set(recs.map((a) => a.date))].sort();
    const dayLinks = ds.slice(0, 8).map((d) => `<a href="/historia/${d}/">${esc(plDay(d))}</a>`).join(", ");
    let vs;
    if (recs.length > avg) vs = `więcej niż średnia ${avg.toFixed(1)} na miesiąc z alertami tego rodzaju w ${year} roku`;
    else if (recs.length < avg) vs = `mniej niż średnia ${avg.toFixed(1)} na miesiąc z alertami tego rodzaju w ${year} roku`;
    else vs = `tyle samo co średnia ${avg.toFixed(1)} na miesiąc z alertami tego rodzaju w ${year} roku`;
    const regionTxt = regions.length ? regions.join(", ") : "brak wskazanego województwa";
    const context =
      `W ${label} było ${komunikaty(recs.length)} rodzaju ${TYPE_META[t][0]}: ${vs}. ` +
      `Województwa w treści komunikatów: ${esc(regionTxt)}. ` +
      `Dni: ${dayLinks}.`;
    const items = recs.map((a) =>
      `<li><a href="/historia/${a.date}/">${esc(a.title || "")}</a></li>`).join("");
    const p = `/historia/${t}/${month}/`;
    const body =
      crumbs([["Alerty RCB", "/"], ["Historia", "/historia.html"],
        [TYPE_META[t][0], `/historia/${t}/`], [label, ""]]) +
      `<h1>${esc(TYPE_META[t][1])} – ${esc(label)}</h1>` +
      `<p class="lead">${context}</p>` +
      `<ul>${items}</ul>`;
    const ld = { "@context": "https://schema.org", "@graph": [
      breadcrumbLd([["Alerty RCB", SITE + "/"], ["Historia", SITE + "/historia.html"],
        [TYPE_META[t][0], `${SITE}/historia/${t}/`], [label, SITE + p]]),
    ] };
    return historiaShell({
      path: p, title: `Alerty RCB: ${TYPE_META[t][0]} — ${label}: ${komunikaty(recs.length)}`,
      desc: `${TYPE_META[t][1]}, ${label}: ${komunikaty(recs.length)} RCB.`,
      body, jsonld: ld,
    });
  }

  if (parts.length === 3 && parts[1] === "wojewodztwo") {
    const slug = parts[2];
    const woj = WOJ.find((w) => WOJ_SLUG[w] === slug);
    if (!woj) return null;
    const recs = alerts.filter((a) => {
      const voivs = a.voivodeships || [];
      if (a.whole || !voivs.length) return true;
      return voivs.includes(woj);
    }).sort((a, b) => b.date.localeCompare(a.date));
    const byM = new Map();
    for (const a of recs) {
      const m = a.date.slice(0, 7);
      if (!byM.has(m)) byM.set(m, []);
      byM.get(m).push(a);
    }
    const blocks = [...byM.keys()].sort().reverse().map((m) => {
      const lis = byM.get(m).map((a) => {
        const whole = (a.whole || !(a.voivodeships || []).length) ? " (cała Polska)" : "";
        return `<li><a href="/historia/${a.date}/">${esc(a.title || "")}</a>${whole}</li>`;
      }).join("");
      return `<h2>${m}</h2><ul>${lis}</ul>`;
    }).join("");
    const p = `/historia/wojewodztwo/${slug}/`;
    const body =
      crumbs([["Alerty RCB", "/"], ["Historia", "/historia.html"], [woj, ""]]) +
      `<h1>Alerty RCB – ${esc(woj)}</h1>` +
      `<p class="lead">${komunikaty(recs.length)} dotyczyło województwa ${esc(woj)} ` +
      "(w tym alerty ogólnopolskie).</p>" +
      blocks;
    const ld = { "@context": "https://schema.org", "@graph": [
      breadcrumbLd([["Alerty RCB", SITE + "/"], ["Historia", SITE + "/historia.html"], [woj, SITE + p]]),
      { "@type": "CollectionPage", name: `Alerty RCB ${woj}`, url: SITE + p, inLanguage: "pl" },
    ] };
    return historiaShell({
      path: p, title: `Alerty RCB ${woj}: ${komunikaty(recs.length)} | Alerty RCB`,
      desc: `Historia alertów RCB dla województwa ${woj}: ${komunikaty(recs.length)}.`,
      body, jsonld: ld,
    });
  }

  return null;
}
