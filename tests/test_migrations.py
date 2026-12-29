"""Migrations that change tables which already hold data."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

NOW = "2026-01-01 00:00:00"


def _upgrade(database: Path, revision: str) -> None:
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{database}", "SESSION_SECRET_KEY": "x" * 32}
    subprocess.run(  # noqa: S603 - fixed command, no outside input
        [sys.executable, "-m", "alembic", "upgrade", revision], check=True, env=env, capture_output=True
    )


def _add_place(connection: sqlite3.Connection) -> None:
    category = connection.execute("SELECT id FROM categories").fetchone()[0]
    connection.execute(
        "INSERT INTO places (id, name, lat, lon, address, category_id, tags, notes, website, phone,"
        " opening_hours_note, timezone, reservation_url, reservation_hint, google_place_id, created_at, updated_at)"
        " VALUES ('p', 'A', 1, 1, '', ?, '[]', '', '', '', '', 'UTC', '', '', '', ?, ?)",
        (category, NOW, NOW),
    )


def test_adding_parents_keeps_what_is_in_the_collections(tmp_path: Path) -> None:
    database = tmp_path / "places.db"
    _upgrade(database, "0003_providers")
    with sqlite3.connect(database) as connection:
        _add_place(connection)
        connection.execute("INSERT INTO collections VALUES ('c', 'Rome', '', ?)", (NOW,))
        connection.execute("INSERT INTO collection_entries VALUES ('c', 'p', 0)")
    _upgrade(database, "head")
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT name, parent_id FROM collections").fetchall() == [("Rome", None)]
        assert connection.execute("SELECT count(*) FROM collection_entries").fetchone() == (1,)


def test_photos_keep_their_cover_and_order(tmp_path: Path) -> None:
    database = tmp_path / "places.db"
    _upgrade(database, "0007_upkeep")
    with sqlite3.connect(database) as connection:
        _add_place(connection)
        connection.executemany(
            "INSERT INTO photos (id, place_id, caption, is_cover, width, height, created_at)"
            " VALUES (?, 'p', '', ?, 1, 1, ?)",
            [("late", 0, "2026-01-03"), ("cover", 1, "2026-01-02"), ("early", 0, "2026-01-01")],
        )
    _upgrade(database, "head")
    with sqlite3.connect(database) as connection:
        rows = connection.execute("SELECT id, position FROM photos ORDER BY position").fetchall()
        assert rows == [("cover", 0), ("early", 1), ("late", 2)]


def test_only_the_workers_tokens_are_removed(tmp_path: Path) -> None:
    database = tmp_path / "places.db"
    _upgrade(database, "0009_closures")
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO users (id, oidc_sub, email, display_name, created_at) VALUES ('u', 's', '', 'A', ?)",
            (NOW,),
        )
        connection.executemany(
            "INSERT INTO auth_sessions (id, user_id, kind, label, created_at, expires_at) VALUES (?, 'u', ?, '', ?, ?)",
            [(kind, kind, NOW, NOW) for kind in ("browser", "api", "worker")],
        )
    _upgrade(database, "head")
    with sqlite3.connect(database) as connection:
        kinds = connection.execute("SELECT kind FROM auth_sessions ORDER BY kind").fetchall()
        assert kinds == [("api",), ("browser",)]
