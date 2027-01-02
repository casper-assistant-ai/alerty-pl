/** Port of server/core.py: who gets an alert and what the message says. */

export const CAT = {
  air: "Zagrożenie z powietrza", drill: "Ćwiczenia i testy syren", water: "Woda niezdatna do picia",
  weather: "Pogoda i powietrze", ordnance: "Niewybuchy i ewakuacje", fire: "Pożary",
  chemical: "Skażenia", other: "Inne komunikaty",
};
export const VOIV = {
  dolnoslaskie: "dolnośląskie", "kujawsko-pomorskie": "kujawsko-pomorskie", lubelskie: "lubelskie",
  lubuskie: "lubuskie", lodzkie: "łódzkie", malopolskie: "małopolskie", mazowieckie: "mazowieckie",
  opolskie: "opolskie", podkarpackie: "podkarpackie", podlaskie: "podlaskie", pomorskie: "pomorskie",
  slaskie: "śląskie", swietokrzyskie: "świętokrzyskie", "warminsko-mazurskie": "warmińsko-mazurskie",
  wielkopolskie: "wielkopolskie", zachodniopomorskie: "zachodniopomorskie",
};
export const SITE = "https://alerty.klioba.com/";
const EMAIL_RE = /^[^@\s<>"']{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$/;

export function cleanPrefs(raw) {
  raw = raw && typeof raw === "object" ? raw : {};
  let vs = raw.voivodeships || [];
  vs = Array.isArray(vs) ? [...new Set(vs.filter((v) => typeof v === "string" && VOIV[v]))].sort() : [];
  return { voivodeships: vs, drills: !!raw.drills };
}

export function validEmail(addr) {
  return typeof addr === "string" && addr.length <= 254 && EMAIL_RE.test(addr.trim());
}

export function regionsOf(alert) {
  const r = alert.regions || {};
  return [new Set(r.voivodeships || alert.voivodeships || []), !!(r.whole && r.whole.length) || !!alert.whole];
}

export function matches(prefs, alert) {
  if (alert.test) return true;
  if (alert.category === "drill" && !prefs.drills) return false;
  const want = new Set(prefs.voivodeships || []);
  if (!want.size) return true;
  const [vs, whole] = regionsOf(alert);
  if (whole) return true;
  if (!vs.size) return true;
  for (const v of want) if (vs.has(v)) return true;
  return false;
}

export function latestMessage(alert) {
  const ups = alert.updates || [];
  if (ups[0] && ups[0].message) return ups[0].message;
  return String(alert.intro || alert.message || "").replace(/^[" ]+|[" ]+$/g, "");
}

export function regionLine(alert) {
  if (alert.test) return "próba, bez obszaru";
  const [vs, whole] = regionsOf(alert);
  if (whole) return "cała Polska";
  if (!vs.size) return "obszar w komunikacie";
  return "woj. " + [...vs].sort().map((v) => VOIV[v] || v).join(", ");
}

export function message(alert, kind) {
  const cat = CAT[alert.category] || CAT.other;
  let head = { new: "Nowy alert", update: "Aktualizacja alertu", test: "TEST" }[kind] || "Alert";
  if (alert.status === "ended" && kind === "update") head = "Odwołanie alertu";
  const subject = `${head}: ${cat} · ${regionLine(alert)}`;
  let body = latestMessage(alert);
  if (body.length > 900) body = body.slice(0, 897) + "…";
  const url = alert.url || SITE;
  return [subject, `${subject}\n\n${body}\n\n${alert.title || ""}\n${url}`, url];
}

export function pushPayload(alert, kind) {
  const [subject, , url] = message(alert, kind);
  return JSON.stringify({
    title: subject, body: latestMessage(alert).slice(0, 240), url,
    tag: alert.id || "alert", kind,
  });
}

export function testAlert(nowIso) {
  return {
    id: "test-" + nowIso.replace(/\D/g, "").slice(0, 14),
    test: true, category: "other",
    title: "TEST — Alert testowy alerty-pl",
    date: nowIso.slice(0, 10), status: "active",
    started_at: nowIso, last_at: nowIso, url: SITE,
    updates: [{ time: null, message: "TEST: To jest próbne powiadomienie alerty-pl. Nic się nie dzieje.",
      ended: false, regions: { voivodeships: [], powiaty: [], whole: [] } }],
    regions: { voivodeships: [], powiaty: [], whole: [] },
  };
}

export function where(prefs) {
  const vs = prefs.voivodeships || [];
  const w = vs.length ? "woj. " + vs.map((v) => VOIV[v]).join(", ") : "cała Polska";
  return w + (prefs.drills ? "" : ", bez ćwiczeń");
}

export function esc(s) {
  return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
