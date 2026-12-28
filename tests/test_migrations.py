"""Migrations that change tables which already hold data."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path


def _upgrade(database: Path, revision: str) -> None:
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{database}", "SESSION_SECRET_KEY": "x" * 32}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", revision], check=True, env=env, capture_output=True)


def test_adding_parents_keeps_what_is_in_the_collections(tmp_path: Path) -> None:
    database = tmp_path / "places.db"
    _upgrade(database, "0003_providers")
    with sqlite3.connect(database) as connection:
        category = connection.execute("SELECT id FROM categories").fetchone()[0]
        now = "2026-01-01 00:00:00"
        connection.execute(
            "INSERT INTO places (id, name, lat, lon, address, category_id, tags, notes, website, phone,"
            " opening_hours_note, timezone, reservation_url, reservation_hint, google_place_id, created_at, updated_at)"
            " VALUES ('p', 'A', 1, 1, '', ?, '[]', '', '', '', '', 'UTC', '', '', '', ?, ?)",
            (category, now, now),
        )
        connection.execute("INSERT INTO collections VALUES ('c', 'Rome', '', ?)", (now,))
        connection.execute("INSERT INTO collection_entries VALUES ('c', 'p', 0)")
    _upgrade(database, "head")
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT name, parent_id FROM collections").fetchall() == [("Rome", None)]
        assert connection.execute("SELECT count(*) FROM collection_entries").fetchone() == (1,)
