"""Lokalna baza SQLite: ustawienia, dziennik wagi, historia sesji i wgrane pliki .fit."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

DB_PATH = Path(os.environ.get("TRENING_DB", Path(__file__).resolve().parent / "data" / "trening.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value REAL NOT NULL);
CREATE TABLE IF NOT EXISTS weights (date TEXT PRIMARY KEY, weight REAL NOT NULL, ftp REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    start TEXT PRIMARY KEY, workout TEXT NOT NULL, duration_s INTEGER NOT NULL,
    avg_power REAL NOT NULL, np REAL NOT NULL, tss REAL NOT NULL,
    avg_hr REAL, avg_cadence REAL, compliance REAL, ftp REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
    start TEXT PRIMARY KEY, name TEXT NOT NULL, shift INTEGER NOT NULL, data BLOB NOT NULL
);
"""


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.executescript(SCHEMA)
    return closing(connection)


def _write(sql, rows):
    with _connect() as connection, connection:
        connection.executemany(sql, rows)


def _read(sql):
    with _connect() as connection:
        return pd.read_sql_query(sql, connection)


def load_settings():
    table = _read("SELECT key, value FROM settings")
    return dict(zip(table["key"], table["value"]))


def save_settings(**values):
    _write("INSERT OR REPLACE INTO settings VALUES (?, ?)", list(values.items()))


def load_weights():
    return _read("SELECT * FROM weights ORDER BY date")


def save_weight(date, weight, ftp):
    _write("INSERT OR REPLACE INTO weights VALUES (?, ?, ?)", [(date, weight, ftp)])


def delete_weights(dates):
    _write("DELETE FROM weights WHERE date = ?", [(d,) for d in dates])


def load_sessions():
    return _read("SELECT * FROM sessions ORDER BY start DESC")


def _upsert_session(connection, row):
    names = ", ".join(row)
    marks = ", ".join("?" * len(row))
    connection.execute(f"INSERT OR REPLACE INTO sessions ({names}) VALUES ({marks})",
                       tuple(row.values()))


def add_ride(row, name, shift, data):
    """Zapisuje sesję razem z plikiem .fit; ten sam start nadpisuje poprzedni wpis."""
    with _connect() as connection, connection:
        _upsert_session(connection, row)
        connection.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?)",
                           (row["start"], name, shift, data))


def update_ride(row, shift):
    with _connect() as connection, connection:
        _upsert_session(connection, row)
        connection.execute("UPDATE files SET shift = ? WHERE start = ?", (shift, row["start"]))


def load_rides():
    """Sesje, które mają zapisany plik .fit (bez samej zawartości pliku)."""
    return _read("SELECT sessions.*, files.name, files.shift FROM sessions "
                 "JOIN files USING (start) ORDER BY start DESC")


def load_file(start):
    with _connect() as connection:
        return connection.execute("SELECT data FROM files WHERE start = ?", (start,)).fetchone()[0]


def delete_sessions(starts):
    keys = [(s,) for s in starts]
    with _connect() as connection, connection:
        connection.executemany("DELETE FROM sessions WHERE start = ?", keys)
        connection.executemany("DELETE FROM files WHERE start = ?", keys)
