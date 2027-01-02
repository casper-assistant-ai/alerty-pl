/** Read and write JSON blobs that may be split across D1 rows. */

const CHUNK = 40000;

export async function readBlob(db, key) {
  const { results } = await db.prepare(
    "SELECT body FROM blobs WHERE key = ? ORDER BY seq",
  ).bind(key).all();
  if (!results || !results.length) return null;
  return results.map((r) => r.body).join("");
}

export async function blobHash(db, key) {
  const row = await db.prepare(
    "SELECT hash FROM blobs WHERE key = ? AND seq = 0",
  ).bind(key).first();
  return row ? row.hash : null;
}

export async function sha256Hex(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function writeBlob(db, key, text, hash = "ingest") {
  await db.prepare("DELETE FROM blobs WHERE key = ?").bind(key).run();
  const stmts = [];
  const body = text == null ? "" : String(text);
  for (let i = 0, seq = 0; i < body.length || seq === 0; seq += 1, i += CHUNK) {
    stmts.push(db.prepare("INSERT INTO blobs VALUES (?,?,?,?)").bind(key, seq, body.slice(i, i + CHUNK), hash));
    if (i + CHUNK >= body.length) break;
  }
  if (stmts.length === 1) await stmts[0].run();
  else await db.batch(stmts);
}
