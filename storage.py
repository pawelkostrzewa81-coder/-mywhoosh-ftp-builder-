"""Baza danych: ustawienia, dziennik wagi, historia sesji i wgrane pliki .fit.

Z ustawionym DATABASE_URL (Streamlit Secrets albo zmienna środowiskowa) dane trafiają
do PostgreSQL. Bez niego do lokalnego pliku SQLite, który w Streamlit Cloud znika
przy restarcie serwera.
"""

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

import pandas as pd
import streamlit as st

DB_PATH = Path(os.environ.get("TRENING_DB", Path(__file__).resolve().parent / "data" / "trening.db"))

TABLES = {
    "settings": "key TEXT PRIMARY KEY, value DOUBLE PRECISION NOT NULL",
    "weights": "date TEXT PRIMARY KEY, weight DOUBLE PRECISION NOT NULL, ftp DOUBLE PRECISION NOT NULL",
    "sessions": """start TEXT PRIMARY KEY, workout TEXT NOT NULL, duration_s INTEGER NOT NULL,
        avg_power DOUBLE PRECISION NOT NULL, np DOUBLE PRECISION NOT NULL,
        tss DOUBLE PRECISION NOT NULL, avg_hr DOUBLE PRECISION, avg_cadence DOUBLE PRECISION,
        compliance DOUBLE PRECISION, ftp DOUBLE PRECISION NOT NULL""",
    "files": "start TEXT PRIMARY KEY, name TEXT NOT NULL, shift INTEGER NOT NULL, data {blob} NOT NULL",
}
IMPORTED = "sqlite_imported"  # znacznik w settings: lokalne dane już przeniesione


class StorageError(Exception):
    """Baza jest nieosiągalna."""


def database_url():
    try:
        url = st.secrets.get("DATABASE_URL")
    except FileNotFoundError:  # brak pliku secrets.toml
        url = None
    return url or os.environ.get("DATABASE_URL")


def is_permanent():
    return bool(database_url())


def _create_tables(connection, blob):
    for name, columns in TABLES.items():
        connection.execute(f"CREATE TABLE IF NOT EXISTS {name} ({columns.format(blob=blob)})")


@contextmanager
def _sqlite():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        _create_tables(connection, "BLOB")
        yield connection


def _import_sqlite(connection):
    """Jednorazowo kopiuje dane z lokalnego pliku do nowej bazy PostgreSQL."""
    if connection.execute("SELECT 1 FROM settings WHERE key = %s", (IMPORTED,)).fetchone():
        return
    if DB_PATH.exists():
        with _sqlite() as local:
            for table in TABLES:
                cursor = local.execute(f"SELECT * FROM {table}")
                names = [column[0] for column in cursor.description]
                marks = ", ".join(["%s"] * len(names))
                for row in cursor:
                    connection.execute(f"INSERT INTO {table} ({', '.join(names)}) VALUES ({marks}) "
                                       "ON CONFLICT DO NOTHING", row)
    connection.execute("INSERT INTO settings VALUES (%s, 1) ON CONFLICT DO NOTHING", (IMPORTED,))


@st.cache_resource(show_spinner="Łączę z bazą danych…")
def _pool(url):
    from psycopg_pool import ConnectionPool

    # prepare_threshold=None: bazy za pośrednikiem połączeń nie obsługują prepared statements.
    pool = ConnectionPool(url, min_size=0, max_size=4, open=True, timeout=20,
                          check=ConnectionPool.check_connection,
                          kwargs={"prepare_threshold": None, "connect_timeout": 15})
    try:
        with pool.connection() as connection:
            _create_tables(connection, "BYTEA")
            _import_sqlite(connection)
    except Exception:
        pool.close()
        raise
    return pool


@contextmanager
def _connect():
    """Transakcja: zatwierdzana na końcu bloku, wycofywana przy wyjątku."""
    url = database_url()
    if not url:
        with _sqlite() as connection:
            yield connection
        return

    import psycopg
    from psycopg_pool import PoolTimeout

    try:
        with _pool(url).connection() as connection:
            yield connection
    except (psycopg.OperationalError, psycopg.ProgrammingError, PoolTimeout) as error:
        raise StorageError(str(error)) from error


def _run(connection, sql, params=()):
    if not isinstance(connection, sqlite3.Connection):
        sql = sql.replace("?", "%s")
    return connection.execute(sql, params)


def _read(sql):
    with _connect() as connection:
        cursor = _run(connection, sql)
        return pd.DataFrame(cursor.fetchall(), columns=[column[0] for column in cursor.description])


def _upsert(connection, table, row):
    """Wstawia wiersz; pierwsza kolumna to klucz, istniejący wpis jest nadpisywany."""
    key, *rest = row
    marks = ", ".join("?" * len(row))
    updates = ", ".join(f"{name} = excluded.{name}" for name in rest)
    _run(connection, f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks}) "
                     f"ON CONFLICT ({key}) DO UPDATE SET {updates}", tuple(row.values()))


def _delete(tables, key, values):
    with _connect() as connection:
        for table in tables:
            for value in values:
                _run(connection, f"DELETE FROM {table} WHERE {key} = ?", (value,))


def load_settings():
    table = _read("SELECT key, value FROM settings")
    return dict(zip(table["key"], table["value"]))


def save_settings(**values):
    with _connect() as connection:
        for key, value in values.items():
            _upsert(connection, "settings", {"key": key, "value": value})


def load_weights():
    return _read("SELECT * FROM weights ORDER BY date")


def save_weight(date, weight, ftp):
    with _connect() as connection:
        _upsert(connection, "weights", {"date": date, "weight": weight, "ftp": ftp})


def delete_weights(dates):
    _delete(["weights"], "date", dates)


def load_sessions():
    return _read("SELECT * FROM sessions ORDER BY start DESC")


def add_ride(row, name, shift, data):
    """Zapisuje sesję razem z plikiem .fit; ten sam start nadpisuje poprzedni wpis."""
    with _connect() as connection:
        _upsert(connection, "sessions", row)
        _upsert(connection, "files", {"start": row["start"], "name": name, "shift": shift, "data": data})


def update_ride(row, shift):
    with _connect() as connection:
        _upsert(connection, "sessions", row)
        _run(connection, "UPDATE files SET shift = ? WHERE start = ?", (shift, row["start"]))


def load_rides():
    """Sesje, które mają zapisany plik .fit (bez samej zawartości pliku)."""
    return _read("SELECT sessions.*, files.name, files.shift FROM sessions "
                 "JOIN files ON files.start = sessions.start ORDER BY sessions.start DESC")


def load_file(start):
    with _connect() as connection:
        return _run(connection, "SELECT data FROM files WHERE start = ?", (start,)).fetchone()[0]


def delete_sessions(starts):
    _delete(["sessions", "files"], "start", starts)
