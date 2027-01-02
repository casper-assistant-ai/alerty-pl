/** Shared Polish text helpers matching scripts/pl_text.py and the HTML builders. */

export function pluralPl(n, one, few, many) {
  n = Math.abs(n | 0);
  if (n === 1) return one;
  if (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14)) return few;
  return many;
}

export function punkty(n) {
  return `${n} ${pluralPl(n, "punkt", "punkty", "punktów")}`;
}

export function nPunkty(n) {
  return `${fmtInt(n)} ${pluralPl(n, "punkt", "punkty", "punktów")} schronienia`;
}

export function komunikaty(n) {
  return `${n} ${pluralPl(n, "komunikat", "komunikaty", "komunikatów")}`;
}

export function miejsca(n) {
  return `${n} ${pluralPl(n, "miejsce", "miejsca", "miejsc")}`;
}

export function ulice(n) {
  return `${n} ${pluralPl(n, "ulica", "ulice", "ulic")}`;
}

export function fmtInt(n) {
  return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

export function fmtDate(iso) {
  const [y, m, d] = iso.split("-");
  return `${d}.${m}.${y}`;
}

export function esc(text) {
  return String(text || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#x27;");
}

export function depthRoot(path) {
  const parts = path.replace(/^\/|\/$/g, "").split("/").filter(Boolean);
  return "../".repeat(parts.length);
}

export function jsonLd(obj) {
  return JSON.stringify(obj);
}

export const SITE = "https://alerty.klioba.com";
export const DATASET = "https://dane.gov.pl/pl/dataset/28058,punkty-schronienia-w-polsce";
export const CSP =
  "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; " +
  "img-src 'self' data: https://services.arcgisonline.com https://wayback.maptiles.arcgis.com " +
  "https://gibs.earthdata.nasa.gov https://planetarycomputer.microsoft.com; " +
  "connect-src 'self' https://alerty-pl-cao.polandcentral.cloudapp.azure.com " +
  "https://nominatim.openstreetmap.org https://s3-us-west-2.amazonaws.com " +
  "https://wayback.maptiles.arcgis.com https://planetarycomputer.microsoft.com " +
  "http://127.0.0.1:8090";
export const ICON =
  "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E" +
  "%3Crect x='3' y='3' width='26' height='26' rx='6' fill='%23c4122f'/%3E" +
  "%3Crect x='11' y='11' width='10' height='10' rx='2' fill='white'/%3E%3C/svg%3E";

export const WOJ_SLUG = {
  "dolnośląskie": "dolnoslaskie",
  "kujawsko-pomorskie": "kujawsko-pomorskie",
  "lubelskie": "lubelskie",
  "lubuskie": "lubuskie",
  "łódzkie": "lodzkie",
  "małopolskie": "malopolskie",
  "mazowieckie": "mazowieckie",
  "opolskie": "opolskie",
  "podkarpackie": "podkarpackie",
  "podlaskie": "podlaskie",
  "pomorskie": "pomorskie",
  "śląskie": "slaskie",
  "świętokrzyskie": "swietokrzyskie",
  "warmińsko-mazurskie": "warminsko-mazurskie",
  "wielkopolskie": "wielkopolskie",
  "zachodniopomorskie": "zachodniopomorskie",
};

export const WOJ_LOC = {
  "dolnośląskie": "dolnośląskim",
  "kujawsko-pomorskie": "kujawsko-pomorskim",
  "lubelskie": "lubelskim",
  "lubuskie": "lubuskim",
  "łódzkie": "łódzkim",
  "małopolskie": "małopolskim",
  "mazowieckie": "mazowieckim",
  "opolskie": "opolskim",
  "podkarpackie": "podkarpackim",
  "podlaskie": "podlaskim",
  "pomorskie": "pomorskim",
  "śląskie": "śląskim",
  "świętokrzyskie": "świętokrzyskim",
  "warmińsko-mazurskie": "warmińsko-mazurskim",
  "wielkopolskie": "wielkopolskim",
  "zachodniopomorskie": "zachodniopomorskim",
};

export const WOJ = [
  "dolnośląskie", "kujawsko-pomorskie", "lubelskie", "lubuskie", "łódzkie",
  "małopolskie", "mazowieckie", "opolskie", "podkarpackie", "podlaskie",
  "pomorskie", "śląskie", "świętokrzyskie", "warmińsko-mazurskie",
  "wielkopolskie", "zachodniopomorskie",
];

export function kindPrefix(kind) {
  return { al: "al", pl: "pl", os: "os" }[kind] || "ul";
}

export function kindLabel(kind) {
  return { al: "al.", pl: "pl.", os: "os." }[kind] || "ul.";
}

export function haversineM(a, b) {
  const r = 6371000;
  const p1 = a.lat * Math.PI / 180;
  const p2 = b.lat * Math.PI / 180;
  const dp = (b.lat - a.lat) * Math.PI / 180;
  const dl = (b.lon - a.lon) * Math.PI / 180;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return Math.round(2 * r * Math.asin(Math.min(1, Math.sqrt(h))));
}
