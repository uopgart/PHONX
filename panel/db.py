import os
import sqlite3
import secrets
import time
from contextlib import contextmanager

DB_PATH = os.environ.get("PANEL_DB_PATH", "./data/panel.db")
os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS proxies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                port INTEGER NOT NULL UNIQUE,
                domain TEXT NOT NULL,
                secret_hex TEXT NOT NULL,
                ad_tag TEXT,
                sponsor_name TEXT,
                public_host TEXT,
                public_port INTEGER,
                autostart INTEGER NOT NULL DEFAULT 1,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )

    # Make sure a panel admin secret exists (this is the "secret" the panel gives you).
    get_or_create_admin_secret()


def get_setting(key: str):
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None


def set_setting(key: str, value: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def get_or_create_admin_secret() -> str:
    # Allow overriding via env var (useful for Railway variables), otherwise
    # persist a generated one in the DB so it survives restarts.
    env_secret = os.environ.get("PANEL_ADMIN_SECRET")
    if env_secret:
        set_setting("admin_secret", env_secret)
        return env_secret

    existing = get_setting("admin_secret")
    if existing:
        return existing

    new_secret = secrets.token_urlsafe(24)
    set_setting("admin_secret", new_secret)
    return new_secret


def list_proxies():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM proxies ORDER BY id").fetchall()]


def get_proxy(proxy_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM proxies WHERE id = ?", (proxy_id,)).fetchone()
        return dict(row) if row else None


def create_proxy(name, port, domain, secret_hex, ad_tag, sponsor_name):
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO proxies (name, port, domain, secret_hex, ad_tag, sponsor_name, autostart, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (name, port, domain, secret_hex, ad_tag, sponsor_name, int(time.time())),
        )
        return cur.lastrowid


def delete_proxy(proxy_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM proxies WHERE id = ?", (proxy_id,))


def set_autostart(proxy_id: int, value: bool):
    with get_conn() as conn:
        conn.execute("UPDATE proxies SET autostart = ? WHERE id = ?", (1 if value else 0, proxy_id))


def set_public_endpoint(proxy_id: int, host: str, port: int):
    with get_conn() as conn:
        conn.execute(
            "UPDATE proxies SET public_host = ?, public_port = ? WHERE id = ?",
            (host, port, proxy_id),
        )
