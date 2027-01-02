-- D1 schema for alerty.klioba.com. The Worker is the only reader in production.
-- Loaders write only changed rows (hash columns).

CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alerts (
  id TEXT PRIMARY KEY,
  date TEXT NOT NULL,
  status TEXT,
  category TEXT,
  ptype TEXT,
  title TEXT,
  message TEXT,
  url TEXT,
  started_at TEXT,
  last_at TEXT,
  whole INTEGER NOT NULL DEFAULT 0,
  voivodeships TEXT NOT NULL DEFAULT '[]',
  powiaty TEXT NOT NULL DEFAULT '[]',
  active INTEGER NOT NULL DEFAULT 0,
  payload TEXT NOT NULL,
  hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS alerts_date ON alerts(date);
CREATE INDEX IF NOT EXISTS alerts_active ON alerts(active);
CREATE INDEX IF NOT EXISTS alerts_ptype ON alerts(ptype);
CREATE INDEX IF NOT EXISTS alerts_category ON alerts(category);

-- Large JSON is split so each INSERT stays under D1's 100 KB SQL statement limit.
CREATE TABLE IF NOT EXISTS blobs (
  key TEXT NOT NULL,
  seq INTEGER NOT NULL,
  body TEXT NOT NULL,
  hash TEXT NOT NULL,
  PRIMARY KEY (key, seq)
);

CREATE TABLE IF NOT EXISTS incursions (
  id TEXT PRIMARY KEY,
  date TEXT,
  payload TEXT NOT NULL,
  hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS places (
  slug TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  woj TEXT NOT NULL,
  powiat TEXT NOT NULL,
  n INTEGER NOT NULL,
  lat REAL,
  lon REAL,
  payload TEXT NOT NULL,
  hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS places_woj ON places(woj);
CREATE INDEX IF NOT EXISTS places_powiat ON places(powiat);

CREATE TABLE IF NOT EXISTS streets (
  place_slug TEXT NOT NULL,
  slug TEXT NOT NULL,
  kind TEXT NOT NULL,
  name TEXT NOT NULL,
  n INTEGER NOT NULL,
  payload TEXT NOT NULL,
  hash TEXT NOT NULL,
  PRIMARY KEY (place_slug, slug)
);

CREATE TABLE IF NOT EXISTS districts (
  place_slug TEXT NOT NULL,
  slug TEXT NOT NULL,
  name TEXT NOT NULL,
  n INTEGER NOT NULL,
  payload TEXT NOT NULL,
  hash TEXT NOT NULL,
  PRIMARY KEY (place_slug, slug)
);

CREATE TABLE IF NOT EXISTS points (
  id TEXT PRIMARY KEY,
  url TEXT NOT NULL UNIQUE,
  place_slug TEXT NOT NULL,
  street_slug TEXT,
  district TEXT,
  addr TEXT NOT NULL,
  display_addr TEXT NOT NULL,
  lat REAL NOT NULL,
  lon REAL NOT NULL,
  access TEXT NOT NULL,
  payload TEXT NOT NULL,
  hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS points_place ON points(place_slug);
CREATE INDEX IF NOT EXISTS points_street ON points(place_slug, street_slug);
CREATE INDEX IF NOT EXISTS points_lat ON points(lat);
CREATE INDEX IF NOT EXISTS points_lon ON points(lon);
CREATE INDEX IF NOT EXISTS points_lat_lon ON points(lat, lon);

CREATE TABLE IF NOT EXISTS woj_hubs (
  slug TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  payload TEXT NOT NULL,
  hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shelter_cells (
  key TEXT PRIMARY KEY,
  body TEXT NOT NULL,
  hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel TEXT NOT NULL,
  address TEXT NOT NULL,
  data TEXT,
  prefs TEXT NOT NULL,
  token TEXT NOT NULL,
  confirmed INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  UNIQUE(channel, address)
);
CREATE INDEX IF NOT EXISTS subs_token ON subs(token);
CREATE INDEX IF NOT EXISTS subs_channel ON subs(channel, confirmed);

CREATE TABLE IF NOT EXISTS tg_links (
  code TEXT PRIMARY KEY,
  prefs TEXT NOT NULL,
  created REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS sent (
  alert TEXT NOT NULL,
  kind TEXT NOT NULL,
  channel TEXT NOT NULL,
  address TEXT NOT NULL,
  at TEXT NOT NULL,
  PRIMARY KEY (alert, kind, channel, address)
);

CREATE TABLE IF NOT EXISTS notify_jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  alert TEXT NOT NULL,
  kind TEXT NOT NULL,
  payload TEXT NOT NULL,
  tries INTEGER NOT NULL DEFAULT 0,
  next_at REAL NOT NULL,
  done INTEGER NOT NULL DEFAULT 0
);
