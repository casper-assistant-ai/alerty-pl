import {
  cleanPrefs, esc, matches, message, pushPayload, testAlert, validEmail, where,
} from "./notify_core.js";
import { sendPush } from "./webpush.js";

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET, POST, OPTIONS",
  "access-control-allow-headers": "Content-Type, Authorization",
};

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...CORS },
  });
}

function htmlPage(title, text) {
  return new Response(
    "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>" +
    `<title>${esc(title)}</title><body style='font-family:system-ui;max-width:36em;margin:3em auto;padding:0 1em'>` +
    `<h1>${esc(title)}</h1><p>${esc(text)}</p><p><a href='https://alerty.klioba.com/'>Alerty RCB — mapa</a></p>`,
    { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } },
  );
}

function token() {
  const b = crypto.getRandomValues(new Uint8Array(18));
  return [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
}

async function readJson(request) {
  const text = await request.text();
  if (text.length > 8192) throw new Error("too large");
  return JSON.parse(text || "{}");
}

function acsParts(conn) {
  const out = {};
  for (const part of String(conn || "").split(";")) {
    const i = part.indexOf("=");
    if (i > 0) out[part.slice(0, i).trim().toLowerCase()] = part.slice(i + 1).trim();
  }
  return out;
}

async function sendAcs(env, to, subject, text, html) {
  const parts = acsParts(env.ACS_CONNECTION);
  const endpoint = (parts.endpoint || "").replace(/\/$/, "");
  const keyB64 = parts.accesskey;
  if (!endpoint || !keyB64 || !env.ACS_SENDER) return false;
  const body = JSON.stringify({
    senderAddress: env.ACS_SENDER,
    content: { subject, plainText: text, html },
    recipients: { to: [{ address: to }] },
  });
  const date = new Date().toUTCString();
  const host = new URL(endpoint).host;
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(body));
  const contentHash = btoa(String.fromCharCode(...new Uint8Array(hash)));
  const path = "/emails:send?api-version=2023-03-31";
  const stringToSign = `POST\n${path}\n${date};${host};${contentHash}`;
  const rawKey = Uint8Array.from(atob(keyB64), (c) => c.charCodeAt(0));
  const cryptoKey = await crypto.subtle.importKey("raw", rawKey, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.sign("HMAC", cryptoKey, new TextEncoder().encode(stringToSign)))));
  const r = await fetch(endpoint + path, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-ms-date": date,
      "x-ms-content-sha256": contentHash,
      authorization: `HMAC-SHA256 SignedHeaders=x-ms-date;host;x-ms-content-sha256&Signature=${sig}`,
    },
    body,
  });
  return r.ok || r.status === 202;
}

async function sendMail(env, to, subject, text, html) {
  if (env.EMAIL && env.EMAIL_FROM) {
    await env.EMAIL.send({
      from: env.EMAIL_FROM,
      to,
      subject,
      text,
      html,
    });
    return true;
  }
  return sendAcs(env, to, subject, text, html);
}

async function tg(env, method, payload) {
  if (!env.TELEGRAM_BOT_TOKEN) return { status: 0, body: {} };
  const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  return { status: r.status, body: await r.json().catch(() => ({})) };
}

export async function handleNotify(request, env, url) {
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  const path = url.pathname.replace(/\/$/, "");
  const db = env.DB;

  if (path === "/api/v1/notify/config" && request.method === "GET") {
    let bot = env.TELEGRAM_BOT_NAME || null;
    if (!bot && env.TELEGRAM_BOT_TOKEN) {
      const me = await tg(env, "getMe", {});
      bot = me.body?.result?.username || null;
    }
    return json({
      vapid_public_key: env.VAPID_PUBLIC_KEY || null,
      telegram_bot: bot,
      email: !!(env.EMAIL && env.EMAIL_FROM) || !!(env.ACS_CONNECTION && env.ACS_SENDER),
      poll_seconds: 20,
    });
  }

  if (path === "/api/v1/notify/push/subscribe" && request.method === "POST") {
    const j = await readJson(request);
    const sub = j.subscription || {};
    const ep = sub.endpoint || "";
    const keys = sub.keys || {};
    if (!(typeof ep === "string" && ep.startsWith("https://") && ep.length < 1000 && keys.p256dh && keys.auth)) {
      return json({ error: "bad subscription" }, 400);
    }
    const clean = { endpoint: ep, keys: { p256dh: String(keys.p256dh).slice(0, 200), auth: String(keys.auth).slice(0, 100) } };
    const prefs = JSON.stringify(cleanPrefs(j.prefs));
    const tok = token();
    await db.prepare(
      `INSERT INTO subs(channel,address,data,prefs,token,confirmed,created) VALUES('push',?,?,?,?,1,?)
       ON CONFLICT(channel,address) DO UPDATE SET data=excluded.data, prefs=excluded.prefs, confirmed=1`,
    ).bind(ep, JSON.stringify(clean), prefs, tok, new Date().toISOString()).run();
    return json({ ok: true });
  }

  if (path === "/api/v1/notify/push/unsubscribe" && request.method === "POST") {
    const j = await readJson(request);
    const r = await db.prepare("DELETE FROM subs WHERE channel='push' AND address=?").bind(String(j.endpoint || "")).run();
    return json({ ok: (r.meta?.changes || 0) > 0 });
  }

  if (path === "/api/v1/notify/telegram/link" && request.method === "POST") {
    if (!env.TELEGRAM_BOT_TOKEN) return json({ error: "telegram not configured" }, 503);
    const j = await readJson(request);
    const code = token().slice(0, 16);
    await db.prepare("INSERT INTO tg_links(code,prefs,created) VALUES(?,?,?)")
      .bind(code, JSON.stringify(cleanPrefs(j.prefs)), Date.now() / 1000).run();
    await db.prepare("DELETE FROM tg_links WHERE created < ?").bind(Date.now() / 1000 - 86400).run();
    let bot = env.TELEGRAM_BOT_NAME;
    if (!bot) {
      const me = await tg(env, "getMe", {});
      bot = me.body?.result?.username;
    }
    if (!bot) return json({ error: "telegram not configured" }, 503);
    return json({ url: `https://t.me/${bot}?start=${code}` });
  }

  if (path === "/api/v1/notify/email/subscribe" && request.method === "POST") {
    const j = await readJson(request);
    const addr = String(j.email || "").trim().toLowerCase();
    if (!validEmail(addr)) return json({ error: "bad e-mail" }, 400);
    const prefs = cleanPrefs(j.prefs);
    const existing = await db.prepare("SELECT token, confirmed FROM subs WHERE channel='email' AND address=?").bind(addr).first();
    const tok = existing?.token || token();
    const confirmed = existing?.confirmed ? 1 : 0;
    await db.prepare(
      `INSERT INTO subs(channel,address,data,prefs,token,confirmed,created) VALUES('email',?,NULL,?,?,?,?)
       ON CONFLICT(channel,address) DO UPDATE SET prefs=excluded.prefs`,
    ).bind(addr, JSON.stringify(prefs), tok, confirmed, new Date().toISOString()).run();
    if (confirmed) return json({ ok: true, confirmed: true });
    const site = env.SITE || "https://alerty.klioba.com";
    const link = `${site}/api/v1/notify/email/confirm?t=${tok}`;
    await sendMail(env, addr, "Potwierdź powiadomienia Alerty RCB",
      `Ktoś (pewnie Ty) zapisał ten adres na powiadomienia o Alertach RCB (${where(prefs)}).\nPotwierdź: ${link}\n\nJeśli to nie Ty, zignoruj ten list.`,
      `<p>Ktoś (pewnie Ty) zapisał ten adres na powiadomienia o Alertach RCB (${esc(where(prefs))}).</p><p><a href="${esc(link)}">Potwierdź powiadomienia</a></p>`);
    return json({ ok: true, confirmed: false });
  }

  if (path === "/api/v1/notify/email/confirm" && request.method === "GET") {
    const row = await db.prepare("SELECT id, channel, address FROM subs WHERE token=?").bind(url.searchParams.get("t") || "").first();
    if (!row || row.channel !== "email") return htmlPage("Link nieważny", "Ten link potwierdzenia nie działa. Zapisz się jeszcze raz na stronie.");
    await db.prepare("UPDATE subs SET confirmed=1 WHERE id=?").bind(row.id).run();
    return htmlPage("Powiadomienia włączone", `Alerty RCB będą przychodzić na ${row.address}. Każdy list ma link do wypisania.`);
  }

  if (path === "/api/v1/notify/email/unsubscribe" && request.method === "GET") {
    const row = await db.prepare("SELECT id, channel, address FROM subs WHERE token=?").bind(url.searchParams.get("t") || "").first();
    if (row && row.channel === "email") {
      await db.prepare("DELETE FROM subs WHERE id=?").bind(row.id).run();
      return htmlPage("Wypisano", `Adres ${row.address} nie dostanie już powiadomień.`);
    }
    return htmlPage("Wypisano", "Tego adresu nie ma na liście.");
  }

  if (path === "/api/v1/notify/telegram/webhook" && request.method === "POST") {
    const secret = env.TELEGRAM_WEBHOOK_SECRET || "";
    if (!secret || request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== secret) {
      return new Response("forbidden", { status: 403 });
    }
    const update = await request.json();
    const m = update.message || {};
    const chat = m.chat || {};
    if (chat.type !== "private") return json({ ok: true });
    const cid = String(chat.id);
    const text = String(m.text || "").trim();
    let reply;
    if (text.startsWith("/start")) {
      const code = text.slice(6).trim();
      const row = code ? await db.prepare("SELECT prefs FROM tg_links WHERE code=?").bind(code).first() : null;
      const prefs = cleanPrefs(row ? JSON.parse(row.prefs) : {});
      const tok = token();
      await db.prepare(
        `INSERT INTO subs(channel,address,data,prefs,token,confirmed,created) VALUES('telegram',?,NULL,?,?,1,?)
         ON CONFLICT(channel,address) DO UPDATE SET prefs=excluded.prefs, confirmed=1`,
      ).bind(cid, JSON.stringify(prefs), tok, new Date().toISOString()).run();
      reply = "Powiadomienia włączone: " + where(prefs) +
        ". Każdy nowy Alert RCB przyjdzie tutaj w ciągu minuty.\n/stop wyłącza, /status pokazuje ustawienia.\n" +
        "Zmiana obszaru: https://alerty.klioba.com/powiadomienia.html";
    } else if (text.startsWith("/stop")) {
      const r = await db.prepare("DELETE FROM subs WHERE channel='telegram' AND address=?").bind(cid).run();
      reply = (r.meta?.changes || 0) ? "Powiadomienia wyłączone." : "Nie masz włączonych powiadomień.";
    } else if (text.startsWith("/status")) {
      const s = await db.prepare("SELECT prefs FROM subs WHERE channel='telegram' AND address=? AND confirmed=1").bind(cid).first();
      reply = s ? "Powiadomienia: " + where(JSON.parse(s.prefs)) : "Powiadomienia wyłączone. /start włącza.";
    } else {
      reply = "Ten bot wysyła Alerty RCB z https://alerty.klioba.com/\n/start — włącz, /stop — wyłącz, /status — ustawienia.";
    }
    await tg(env, "sendMessage", { chat_id: Number(cid), text: reply, disable_web_page_preview: true });
    return json({ ok: true });
  }

  if (path === "/api/v1/notify/admin/test" && request.method === "POST") {
    const tok = env.ADMIN_TOKEN || "";
    if (!tok || request.headers.get("Authorization") !== "Bearer " + tok) return json({ error: "unauthorized" }, 401);
    const body = await readJson(request);
    if (body.all) return json({ error: "admin test sends only to the listed admin targets" }, 400);
    const targets = {
      email: body.email || [],
      telegram: body.telegram || [],
      push: body.push || [],
    };
    if (![...targets.email, ...targets.telegram, ...targets.push].length) {
      return json({ error: "admin test needs email, telegram or push targets" }, 400);
    }
    const alert = testAlert(new Date().toISOString());
    const n = await dispatch(env, alert, "test", targets);
    return json({ sent: n, alert: alert.id });
  }

  return json({ error: "not found" }, 404);
}

async function alreadySent(db, alertId, kind, channel, address) {
  const row = await db.prepare(
    "SELECT 1 AS ok FROM sent WHERE alert=? AND kind=? AND channel=? AND address=?",
  ).bind(alertId, kind, channel, address).first();
  return !!row;
}

async function markSent(db, alertId, kind, channel, address) {
  await db.prepare(
    "INSERT OR IGNORE INTO sent(alert,kind,channel,address,at) VALUES(?,?,?,?,?)",
  ).bind(alertId, kind, channel, address, new Date().toISOString()).run();
}

export async function dispatch(env, alert, kind, targets = null) {
  if (env.NOTIFY_ENABLED !== "1") return { telegram: 0, email: 0, push: 0, skipped: "notify disabled" };
  const db = env.DB;
  const n = { telegram: 0, email: 0, push: 0 };
  const { results } = await db.prepare("SELECT channel, address, data, prefs, token FROM subs WHERE confirmed=1").all();
  for (const s of results || []) {
    if (targets) {
      const want = new Set((targets[s.channel] || []).map(String));
      if (!want.has(String(s.address))) continue;
    }
    const prefs = JSON.parse(s.prefs);
    if (!matches(prefs, alert)) continue;
    if (await alreadySent(db, alert.id, kind, s.channel, s.address)) continue;
    try {
      if (s.channel === "telegram") {
        const [subject, , url] = message(alert, kind);
        const text = `<b>${esc(subject)}</b>\n\n${esc((alert.updates && alert.updates[0] && alert.updates[0].message) || "")}\n\n<a href="${esc(url)}">${esc(alert.title || "")}</a>`;
        const r = await tg(env, "sendMessage", {
          chat_id: Number(s.address), text: text.slice(0, 4000), parse_mode: "HTML", disable_web_page_preview: true,
        });
        if (r.status === 403) await db.prepare("DELETE FROM subs WHERE channel='telegram' AND address=?").bind(s.address).run();
        if (r.status === 200) { n.telegram++; await markSent(db, alert.id, kind, s.channel, s.address); }
      } else if (s.channel === "email") {
        const [subject, text, url] = message(alert, kind);
        const off = `${env.SITE || "https://alerty.klioba.com"}/api/v1/notify/email/unsubscribe?t=${s.token}`;
        const ok = await sendMail(env, s.address, subject, text + `\n\n—\nalerty-pl, strona nieoficjalna. Wypisz się: ${off}`,
          `<h2>${esc(subject)}</h2><p>${esc(text)}</p><p><a href="${esc(url)}">${esc(alert.title || "")}</a></p><p><a href="${esc(off)}">wypisz się</a></p>`);
        if (ok) { n.email++; await markSent(db, alert.id, kind, s.channel, s.address); }
      } else if (s.channel === "push") {
        const sub = JSON.parse(s.data);
        const r = await sendPush(sub, pushPayload(alert, kind), env);
        if (r.status === 404 || r.status === 410) {
          await db.prepare("DELETE FROM subs WHERE channel='push' AND address=?").bind(s.address).run();
        }
        if (r.ok) { n.push++; await markSent(db, alert.id, kind, s.channel, s.address); }
      }
    } catch {
      // retry later via notify_jobs
    }
  }
  return n;
}

export async function enqueue(env, alert, kind) {
  await env.DB.prepare(
    "INSERT INTO notify_jobs(alert,kind,payload,tries,next_at,done) VALUES(?,?,?,0,?,0)",
  ).bind(alert.id, kind, JSON.stringify(alert), Date.now() / 1000).run();
}

export async function retryJobs(env) {
  const now = Date.now() / 1000;
  const { results } = await env.DB.prepare(
    "SELECT id, payload, kind, tries FROM notify_jobs WHERE done=0 AND next_at<=? ORDER BY id LIMIT 10",
  ).bind(now).all();
  for (const job of results || []) {
    const alert = JSON.parse(job.payload);
    await dispatch(env, alert, job.kind);
    const tries = job.tries + 1;
    if (tries >= 5) {
      await env.DB.prepare("UPDATE notify_jobs SET done=1, tries=? WHERE id=?").bind(tries, job.id).run();
    } else {
      await env.DB.prepare("UPDATE notify_jobs SET tries=?, next_at=? WHERE id=?").bind(tries, now + 60 * tries, job.id).run();
    }
  }
}

export async function hmacOk(secret, body, header) {
  if (!secret || !header) return false;
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(body));
  const hex = [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
  return hex === header.replace(/^sha256=/, "");
}
