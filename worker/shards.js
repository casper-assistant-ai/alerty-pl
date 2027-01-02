/** Read one small shelter shard. R2 in production, a local directory in tests. */

export async function readShard(env, key) {
  if (env.SHARDS) {
    const obj = await env.SHARDS.get(key);
    if (obj) return obj.text();
  }
  if (env.ASSETS) {
    const res = await env.ASSETS.fetch(new URL("/shards/" + key, "https://alerty.klioba.com"));
    if (res.ok) return res.text();
  }
  return null;
}

export async function readShardJson(env, key) {
  const text = await readShard(env, key);
  if (text == null) return null;
  return JSON.parse(text);
}

export function cellKey(lat, lon, cell = 0.05) {
  return `${Math.floor(lat / cell)}_${Math.floor(lon / cell)}`;
}
