/** Web Push (RFC 8291) and VAPID (RFC 8292) with Web Crypto. */

function b64urlToBytes(s) {
  const pad = "=".repeat((4 - (s.length % 4)) % 4);
  const raw = atob((s + pad).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

function bytesToB64url(buf) {
  const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function concat(...parts) {
  const n = parts.reduce((a, p) => a + p.length, 0);
  const out = new Uint8Array(n);
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}

async function hkdf(salt, ikm, info, len) {
  const key = await crypto.subtle.importKey("raw", ikm, "HKDF", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "HKDF", hash: "SHA-256", salt, info }, key, len * 8);
  return new Uint8Array(bits);
}

async function importVapidPrivate(rawB64) {
  const d = b64urlToBytes(rawB64);
  // raw 32-byte scalar or PKCS8; try JWK from public+private if needed
  if (d.length === 32) {
    return crypto.subtle.importKey("jwk", {
      kty: "EC", crv: "P-256", d: bytesToB64url(d), x: "", y: "", ext: true,
    }, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]).catch(() => null);
  }
  try {
    return await crypto.subtle.importKey("pkcs8", d, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  } catch {
    return crypto.subtle.importKey("raw", d, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  }
}

export async function vapidAuth(endpoint, publicKey, privateKey, subject) {
  const aud = new URL(endpoint).origin;
  const header = bytesToB64url(new TextEncoder().encode(JSON.stringify({ typ: "JWT", alg: "ES256" })));
  const payload = bytesToB64url(new TextEncoder().encode(JSON.stringify({
    aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: subject,
  })));
  const data = new TextEncoder().encode(`${header}.${payload}`);
  let key = await importVapidPrivate(privateKey);
  if (!key) {
    // JWK from uncompressed public key (65 bytes) + 32-byte private
    const pub = b64urlToBytes(publicKey);
    const priv = b64urlToBytes(privateKey);
    key = await crypto.subtle.importKey("jwk", {
      kty: "EC", crv: "P-256",
      x: bytesToB64url(pub.slice(1, 33)),
      y: bytesToB64url(pub.slice(33, 65)),
      d: bytesToB64url(priv.length === 32 ? priv : priv.slice(-32)),
      ext: true,
    }, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  }
  const sig = new Uint8Array(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, data));
  // WebCrypto ECDSA is IEEE P1363 (r||s), which JWT ES256 wants
  const jwt = `${header}.${payload}.${bytesToB64url(sig)}`;
  return `vapid t=${jwt}, k=${publicKey}`;
}

export async function encryptPayload(subscription, plaintext) {
  const userPub = b64urlToBytes(subscription.keys.p256dh);
  const auth = b64urlToBytes(subscription.keys.auth);
  const local = await crypto.subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, true, ["deriveBits"]);
  const localPub = new Uint8Array(await crypto.subtle.exportKey("raw", local.publicKey));
  const userKey = await crypto.subtle.importKey("raw", userPub, { name: "ECDH", namedCurve: "P-256" }, false, []);
  const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: "ECDH", public: userKey }, local.privateKey, 256));
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const ikm = await hkdf(auth, shared, concat(new TextEncoder().encode("WebPush: info\0"), userPub, localPub), 32);
  const cek = await hkdf(salt, ikm, new TextEncoder().encode("Content-Encoding: aes128gcm\0"), 16);
  const nonce = await hkdf(salt, ikm, new TextEncoder().encode("Content-Encoding: nonce\0"), 12);
  const aes = await crypto.subtle.importKey("raw", cek, "AES-GCM", false, ["encrypt"]);
  const padded = concat(new TextEncoder().encode(plaintext), new Uint8Array([2]));
  const cipher = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce }, aes, padded));
  const rs = new Uint8Array([0, 0, 16, 0]); // 4096
  return concat(salt, rs, new Uint8Array([localPub.length]), localPub, cipher);
}

export async function sendPush(subscription, payload, env, fetchImpl = fetch) {
  if (!env.VAPID_PRIVATE_KEY || !env.VAPID_PUBLIC_KEY) return { ok: false, status: 0 };
  const body = await encryptPayload(subscription, payload);
  const auth = await vapidAuth(subscription.endpoint, env.VAPID_PUBLIC_KEY, env.VAPID_PRIVATE_KEY,
    env.VAPID_SUBJECT || "mailto:casper.assistant.ai@gmail.com");
  const r = await fetchImpl(subscription.endpoint, {
    method: "POST",
    headers: {
      authorization: auth,
      "content-encoding": "aes128gcm",
      "content-type": "application/octet-stream",
      ttl: "3600",
      urgency: "high",
    },
    body,
  });
  return { ok: r.ok, status: r.status };
}
