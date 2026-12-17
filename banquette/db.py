import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS reservations (
  id INTEGER PRIMARY KEY,
  token TEXT NOT NULL UNIQUE,
  code TEXT NOT NULL UNIQUE,
  restaurant_id TEXT NOT NULL,
  date TEXT NOT NULL,
  time TEXT NOT NULL,
  start_at INTEGER NOT NULL,
  end_at INTEGER NOT NULL,
  party INTEGER NOT NULL,
  area TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'booked'
    CHECK (status IN ('booked','arrived','seated','completed','no_show','cancelled')),
  source TEXT NOT NULL,
  name TEXT NOT NULL,
  email TEXT NOT NULL DEFAULT '',
  phone TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL,
  reminded_at INTEGER
);
CREATE INDEX IF NOT EXISTS res_by_time ON reservations (restaurant_id, start_at);
CREATE INDEX IF NOT EXISTS res_by_email ON reservations (email);
CREATE TABLE IF NOT EXISTS reservation_tables (
  reservation_id INTEGER NOT NULL REFERENCES reservations(id) ON DELETE CASCADE,
  table_id TEXT NOT NULL,
  PRIMARY KEY (reservation_id, table_id)
);
CREATE TABLE IF NOT EXISTS closures (
  restaurant_id TEXT NOT NULL, date TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (restaurant_id, date)
);
CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY, restaurant_id TEXT NOT NULL, date TEXT NOT NULL, party INTEGER NOT NULL,
  earliest TEXT NOT NULL, latest TEXT NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL,
  created_at INTEGER NOT NULL, notified_at INTEGER,
  UNIQUE (restaurant_id, date, email)
);
CREATE TABLE IF NOT EXISTS emails (
  id INTEGER PRIMARY KEY, recipient TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
  status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL, next_try_at INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, expires_at INTEGER NOT NULL);
"""


class Database:
    def __init__(self, path):
        self.path = str(path)
        with self.read() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)

    def _open(self):
        c = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c

    @contextmanager
    def read(self):
        c = self._open()
        try:
            yield c
        finally:
            c.close()

    @contextmanager
    def write(self):
        """One writer at a time: IMMEDIATE takes the lock before we look for a free table,
        so two guests can never be given the same one."""
        c = self._open()
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.execute("COMMIT")
        except BaseException:
            if c.in_transaction:
                c.execute("ROLLBACK")
            raise
        finally:
            c.close()
