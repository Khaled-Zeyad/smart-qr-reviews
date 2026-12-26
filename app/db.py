import secrets
import sqlite3
from contextlib import contextmanager
from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS shops (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  slug TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL DEFAULT '',
  maps_url TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT 'shop',      -- barber | cafe | shop
  logo TEXT NOT NULL DEFAULT '',              -- file name inside data/logos
  status TEXT NOT NULL DEFAULT 'active',      -- active | paused | demo
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
  lang TEXT NOT NULL,                         -- masri | english | fusha | franco
  text TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'template'     -- template | ai
);
CREATE INDEX IF NOT EXISTS idx_reviews_shop ON reviews(shop_id);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
  type TEXT NOT NULL,                         -- scan | copy | click
  ts TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_events_shop ON events(shop_id, type, ts);
"""

_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # # no ambiguous characters (l, i, o, 0, 1)


def new_slug(conn, n=6):
    while True:
        s = "".join(secrets.choice(_ALPHABET) for _ in range(n))
        if not conn.execute("SELECT 1 FROM shops WHERE slug=?", (s,)).fetchone():
            return s


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        if not c.execute("SELECT 1 FROM shops WHERE status='demo'").fetchone():
            c.execute("INSERT INTO shops(slug, name, status) VALUES('demo', '', 'demo')")
