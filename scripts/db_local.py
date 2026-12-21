"""Start a REAL local PostgreSQL 16 (bundled by the `pgserver` package) for development without Docker.

Usage: python scripts/db_local.py        # prints DATABASE_URL and keeps the server running (Ctrl+C to stop)
"""
import time
from pathlib import Path

import pgserver

path = Path(__file__).resolve().parent.parent / ".pgdata"
srv = pgserver.get_server(path, cleanup_mode=None)
uri = srv.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)
print(f"DATABASE_URL={uri}", flush=True)
try:
    while True:
        time.sleep(3600)
except KeyboardInterrupt:
    srv.cleanup()
