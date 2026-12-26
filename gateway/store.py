"""SQLite の読み書き。キーは SHA-256 だけを保存し、値そのものは残さない。"""
import contextlib
import hashlib
import json
import os
import pathlib
import sqlite3

DB = "/state/gateway.db"
CONFIG = json.loads(os.environ.get("CONFIG") or pathlib.Path(__file__).with_name("config.json").read_text(encoding="utf-8"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS keys (
    key_id TEXT PRIMARY KEY, role TEXT NOT NULL, key_sha256 TEXT NOT NULL UNIQUE,
    models TEXT NOT NULL, hour_limit INTEGER, day_limit INTEGER);
CREATE TABLE IF NOT EXISTS models (name TEXT PRIMARY KEY, price INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY, key_id TEXT NOT NULL, ts REAL NOT NULL, cost INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS usage_by_key ON usage (key_id, ts);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, key_id TEXT, model TEXT NOT NULL,
    max_tokens INTEGER NOT NULL, decision TEXT NOT NULL, cost INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL, key_ids TEXT NOT NULL);
"""


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


@contextlib.contextmanager
def read():
    with contextlib.closing(connect()) as conn:
        yield conn


@contextlib.contextmanager
def write():
    """書き込みのトランザクション。BEGIN IMMEDIATE なので、中の処理は1つずつ順に実行される。"""
    with contextlib.closing(connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")


def init():
    """設定ファイルのモデルとキーを読み込む。同じ名前のものは、起動のたびに設定ファイルの値へ戻す。"""
    with contextlib.closing(connect()) as conn:
        conn.executescript(SCHEMA)
    with write() as conn:
        for name, price in CONFIG["models"].items():
            conn.execute("INSERT INTO models VALUES (?, ?) ON CONFLICT (name) DO UPDATE SET price = excluded.price", (name, price))
        for k in CONFIG["keys"]:
            conn.execute(
                "INSERT OR REPLACE INTO keys VALUES (?, ?, ?, ?, ?, ?)",
                (k["key_id"], k["role"], digest(k["key"]), json.dumps(k.get("models", [])), k.get("hour_limit"), k.get("day_limit")),
            )


def find_key(value: str) -> dict | None:
    with read() as conn:
        row = conn.execute("SELECT * FROM keys WHERE key_sha256 = ?", (digest(value),)).fetchone()
    return dict(row) if row else None


def price_of(model: str) -> int | None:
    with read() as conn:
        row = conn.execute("SELECT price FROM models WHERE name = ?", (model,)).fetchone()
    return row["price"] if row else None
