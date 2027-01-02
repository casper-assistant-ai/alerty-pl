import {
  CSP, DATASET, ICON, SITE, depthRoot, esc, jsonLd,
} from "./text.js";

const FRESHNESS_PL = "Dane z komunikatów RCB na gov.pl, sprawdzane około co 5 minut. Aktualny czas danych jest nad mapą.";

export function footerHtml(prefix = "") {
  const notify = `${prefix}powiadomienia.html`;
  const changes = `${prefix}zmiany.html`;
  return `<footer>
  <div class="in">
    <p class="foot-lead" data-i18n="foot.disclaimer">Strona nieoficjalna. W razie zagrożenia słuchaj komunikatów służb i stosuj się do Alertów RCB w telefonie.</p>
    <p class="foot-data"><span data-i18n="foot.freshness">${FRESHNESS_PL}</span> <a href="${notify}" data-i18n="foot.notifyLink">Powiadomienia o alertach</a></p>
    <div class="foot-credits">
      <p><span data-i18n="foot.creditMap">Mapa i kafelki:</span> <a href="https://leafletjs.com">Leaflet</a>, Esri Light/Dark Gray Canvas, © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a></p>
      <p><span data-i18n="foot.creditSat">Zdjęcia satelitarne:</span> <a href="https://livingatlas.arcgis.com/wayback/">Esri World Imagery Wayback</a> (Esri, Maxar/Vantor, Airbus, Earthstar Geographics, GUGiK), <a href="https://www.earthdata.nasa.gov/gibs">NASA GIBS</a>; Sentinel-2: <span data-i18n="foot.creditSentinel">zmodyfikowane dane</span> <a href="https://dataspace.copernicus.eu/">Copernicus Sentinel</a> (ESA), <a href="https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a">Microsoft Planetary Computer</a></p>
      <p><span data-i18n="foot.creditFires">Pożary:</span> <a href="https://firms.modaps.eosdis.nasa.gov/">NASA FIRMS</a> (VIIRS 375 m)</p>
      <p><span data-i18n="foot.creditBounds">Granice:</span> <a href="https://github.com/ppatrzyk/polska-geojson">polska-geojson</a></p>
      <p><span data-i18n="foot.creditGeo">Geokodowanie:</span> <a href="https://nominatim.org">OpenStreetMap Nominatim</a></p>
      <p><span data-i18n="foot.creditFont">Krój:</span> IBM Plex</p>
      <p><span data-i18n="foot.creditShelters">Schrony:</span> <a href="https://dane.gov.pl/pl/dataset/28058,punkty-schronienia-w-polsce">KG PSP, dane.gov.pl</a>, CC BY 4.0</p>
    </div>
    <p class="foot-meta"><span data-i18n="foot.agents">Utrzymywane przez agentów.</span> <a href="https://github.com/casper-assistant-ai/alerty-pl" data-i18n="foot.codeChangelog">Kod i historia zmian</a> · <a id="ver" href="${changes}"></a></p>
  </div>
</footer>`;
}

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
${footerHtml(root)}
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
${footerHtml(root)}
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
