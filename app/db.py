"""Settings and the shared connection pool to Neon (PostgreSQL)."""

from __future__ import annotations

import atexit
import json
import os
import re
import socket
import threading
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))


def _load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


_load_env()
DATABASE_URL = os.environ.get("DATABASE_URL", "")
SECRET_KEY = os.environ.get("SECRET_KEY", "")
# Tests use their own schema so they never touch real data.
SCHEMA = re.sub(r"[^a-z0-9_]", "", os.environ.get("DFMS_SCHEMA", "").lower())
if not DATABASE_URL or not SECRET_KEY:
    raise SystemExit("DATABASE_URL and SECRET_KEY must be set (in .env or the host's settings).")


def _hostaddr(url: str) -> dict:
    """Some home routers refuse to look up Neon's address. Ask Cloudflare instead in that case."""
    match = re.search(r"@([^/:?]+)", url)
    if not match:
        return {}
    host = match.group(1)
    try:
        socket.getaddrinfo(host, 5432)
        return {}
    except OSError:
        pass
    req = urllib.request.Request(f"https://cloudflare-dns.com/dns-query?name={host}&type=A",
                                 headers={"accept": "application/dns-json"})
    answers = json.load(urllib.request.urlopen(req, timeout=15)).get("Answer", [])
    ips = [a["data"] for a in answers if a.get("type") == 1]
    return {"hostaddr": ips[0]} if ips else {}


def _configure(conn) -> None:
    if SCHEMA:
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        conn.execute(f"SET search_path TO {SCHEMA}")
        conn.commit()


ON_VERCEL = bool(os.environ.get("VERCEL"))

# On Vercel the app sleeps between visits, so check each link before use (cheap: the database is next door).
pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=3 if ON_VERCEL else 6, open=False, timeout=30,
                      kwargs={"row_factory": dict_row, "connect_timeout": 20, **_hostaddr(DATABASE_URL)},
                      max_idle=240, configure=_configure,  # Neon closes idle links after ~5 min
                      check=ConnectionPool.check_connection if ON_VERCEL else None)
SCHEMA_VERSION = "4"  # bump whenever schema.sql changes
_ready = False
_ready_lock = threading.Lock()


def init_db() -> None:
    """Open the pool and create any missing tables. Runs once, on first use."""
    global _ready
    with _ready_lock:
        if _ready:
            return
        if pool.closed:
            pool.open(wait=True)
            atexit.register(pool.close)
        with pool.connection() as conn, conn.transaction():
            # Fast path (one tiny query): tables are already at this version.
            if conn.execute("SELECT to_regclass('app_meta') AS t").fetchone()["t"]:
                row = conn.execute("SELECT value FROM app_meta WHERE key = 'schema'").fetchone()
                if row and row["value"] == SCHEMA_VERSION:
                    _ready = True
                    return
            conn.execute((ROOT / "app" / "schema.sql").read_text(encoding="utf-8"))
            conn.execute("INSERT INTO settings (id) VALUES (1) ON CONFLICT DO NOTHING")
            conn.execute("""INSERT INTO app_meta (key, value) VALUES ('schema', %s)
                            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value""", (SCHEMA_VERSION,))
        _ready = True


@contextmanager
def tx():
    """One database transaction: committed at the end, rolled back on any error."""
    if not _ready:
        init_db()
    with pool.connection() as conn:
        with conn.transaction():
            yield conn


def now_ist() -> datetime:
    return datetime.now(IST)
