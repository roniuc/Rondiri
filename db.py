"""SQLite. Деньги хранятся в целых рублях."""
import sqlite3
import threading
import time
from contextlib import contextmanager

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, balance INTEGER NOT NULL DEFAULT 0,
  currency TEXT NOT NULL DEFAULT 'RUB', ref_by INTEGER, api_key TEXT UNIQUE, created INTEGER);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, category TEXT, title TEXT, subtitle TEXT,
  description TEXT, price INTEGER NOT NULL CHECK(price>0), color TEXT, icon TEXT,
  warranty TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS stock(id INTEGER PRIMARY KEY, product_id INTEGER, content TEXT, order_id INTEGER);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER, product_id INTEGER,
  price INTEGER, content TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, user_id INTEGER, method TEXT, amount INTEGER,
  total INTEGER, status TEXT NOT NULL DEFAULT 'new', external_id TEXT UNIQUE, created INTEGER);
CREATE TABLE IF NOT EXISTS reviews(order_id INTEGER PRIMARY KEY, user_id INTEGER, product_id INTEGER,
  stars INTEGER, text TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS waitlist(user_id INTEGER, product_id INTEGER, PRIMARY KEY(user_id, product_id));
CREATE TABLE IF NOT EXISTS support(id INTEGER PRIMARY KEY, user_id INTEGER, from_admin INTEGER,
  text TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS ref_rewards(id INTEGER PRIMARY KEY, referrer INTEGER, order_id INTEGER UNIQUE,
  amount INTEGER, due INTEGER, paid INTEGER NOT NULL DEFAULT 0);
"""

_lock = threading.RLock()
_conn = None


def init(path=None):
    global _conn
    _conn = sqlite3.connect(path or config.DB_PATH, check_same_thread=False, isolation_level=None)
    _conn.row_factory = sqlite3.Row
    _conn.executescript(SCHEMA)


@contextmanager
def tx():
    """Атомарная транзакция: либо всё, либо ничего."""
    with _lock:
        _conn.execute("BEGIN IMMEDIATE")
        try:
            yield _conn
            _conn.execute("COMMIT")
        except BaseException:
            _conn.execute("ROLLBACK")
            raise


def q(sql, *args):
    with _lock:
        return [dict(r) for r in _conn.execute(sql, args).fetchall()]


def one(sql, *args):
    rows = q(sql, *args)
    return rows[0] if rows else None


def run(sql, *args):
    with _lock:
        return _conn.execute(sql, args).lastrowid


def now():
    return int(time.time())
