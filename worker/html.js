import {
  CSP, DATASET, ICON, SITE, depthRoot, esc, fmtDate, jsonLd,
} from "./text.js";

export function schronyShell({ path, title, desc, canonical, body, jsonld, robots = "index,follow", dataDate }) {
  const root = depthRoot(path);
  const robotsTag = robots !== "index,follow" ? `<meta name="robots" content="${esc(robots)}">\n` : "";
  return `<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)}</title>
<meta name="description" content="${esc(desc)}">
${robotsTag}<link rel="canonical" href="${esc(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Alerty RCB">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(desc)}">
<meta property="og:url" content="${esc(canonical)}">
<meta property="og:image" content="${SITE}/og.png">
<meta property="og:locale" content="pl_PL">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${esc(title)}">
<meta name="twitter:description" content="${esc(desc)}">
<meta name="twitter:image" content="${SITE}/og.png">
<meta name="color-scheme" content="light dark">
<link rel="stylesheet" href="${root}style.css">
<link rel="stylesheet" href="${root}schrony-pages.css">
<link rel="manifest" href="${root}manifest.webmanifest">
<link rel="icon" href="${ICON}">
<script type="application/ld+json">${jsonLd(jsonld)}</script>
</head>
<body>
<header class="top">
  <a class="skip" href="#main">Przejdź do treści</a>
  <a class="logo" href="${root}"><span class="mark" aria-hidden="true"></span>Alerty RCB</a>
  <nav class="tabs" aria-label="Strony">
    <a href="${root}">Mapa</a>
    <a href="${root}schrony.html">Schrony</a>
    <a href="${root}historia.html">Historia</a>
    <a href="${root}analityka.html">Analityka</a>
    <a href="${root}blog/">Blog</a>
  </nav>
  <a class="src mono" href="${DATASET}">źródło: KG PSP, dane.gov.pl</a>
</header>
<main id="main" class="seo-page" tabindex="-1">
${body}
</main>
<footer>
  <div class="in">
    <p>Źródło: Komenda Główna Państwowej Straży Pożarnej, „Punkty schronienia w Polsce”
    (<a href="${DATASET}">dane.gov.pl</a>), CC BY 4.0. Stan danych: ${fmtDate(dataDate)}.
    Strona nieoficjalna. Mapa: <a href="${root}schrony.html">punkty schronienia</a>,
    <a href="${root}">alerty RCB</a>.</p>
  </div>
</footer>
<script src="${root}schrony-map.js" defer></script>
</body>
</html>
`;
}

export function historiaShell({ path, title, desc, body, jsonld }) {
  const root = depthRoot(path);
  const canonical = SITE + path;
  return `<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)}</title>
<meta name="description" content="${esc(desc)}">
<link rel="canonical" href="${esc(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Alerty RCB">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(desc)}">
<meta property="og:url" content="${esc(canonical)}">
<meta property="og:image" content="${SITE}/og.png">
<meta property="og:locale" content="pl_PL">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${esc(title)}">
<meta name="twitter:description" content="${esc(desc)}">
<meta name="twitter:image" content="${SITE}/og.png">
<meta name="color-scheme" content="light dark">
<link rel="stylesheet" href="${root}style.css">
<link rel="stylesheet" href="${root}schrony-pages.css">
<link rel="manifest" href="${root}manifest.webmanifest">
<link rel="icon" href="${ICON}">
<script type="application/ld+json">${jsonLd(jsonld)}</script>
</head>
<body>
<header class="top">
  <a class="skip" href="#main">Przejdź do treści</a>
  <a class="logo" href="${root}"><span class="mark" aria-hidden="true"></span>Alerty RCB</a>
  <nav class="tabs" aria-label="Strony">
    <a href="${root}">Mapa</a>
    <a href="${root}schrony.html">Schrony</a>
    <a href="${root}historia.html">Historia</a>
    <a href="${root}blog/">Blog</a>
  </nav>
</header>
<main id="main" class="seo-page" tabindex="-1">
${body}
</main>
<footer>
  <div class="in">
    <p>Źródło: <a href="https://www.gov.pl/web/rcb/komunikaty">komunikaty RCB na gov.pl</a>.
    Strona nieoficjalna. <a href="${root}historia.html">Archiwum z wyszukiwaniem</a>.</p>
  </div>
</footer>
</body>
</html>
`;
}

export function crumbs(items) {
  const bits = items.map(([name, href]) => (href ? `<a href="${esc(href)}">${esc(name)}</a>` : esc(name)));
  return `<p class="crumbs">${bits.join(" → ")}</p>`;
}

export function breadcrumbLd(items) {
  return {
    "@type": "BreadcrumbList",
    itemListElement: items.map(([name, url], i) => ({
      "@type": "ListItem", position: i + 1, name, item: url,
    })),
  };
}

export function mapBlock(root, lat, lon, zoom, pointsHref, label) {
  return (
    `<div class="map-ph" id="mapa" data-root="${esc(root)}" data-lat="${lat.toFixed(5)}" ` +
    `data-lon="${lon.toFixed(5)}" data-zoom="${zoom}" data-points="${esc(pointsHref)}" ` +
    `data-label="${esc(label)}">` +
    `<button type="button" class="btn" id="show-map">Pokaż mapę</button></div>`
  );
}
