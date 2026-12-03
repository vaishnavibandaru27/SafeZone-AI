import os
import sqlite3
import pymysql
import pymysql.cursors
from backend.config import Config

_db_mode = None  # 'mysql' or 'sqlite'

def detect_db_connection():
    """Attempts MySQL connection, returns ('mysql', conn) or ('sqlite', None)."""
    global _db_mode
    if Config.DB_ENGINE == "sqlite":
        _db_mode = "sqlite"
        return "sqlite", None
    if Config.DB_ENGINE != "mysql":
        raise RuntimeError("Unsupported database engine")
    try:
        conn = pymysql.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            cursorclass=pymysql.cursors.DictCursor,
            connect_timeout=2
        )
        _db_mode = 'mysql'
        return 'mysql', conn
    except Exception as e:
        if Config.DB_FALLBACK_SQLITE:
            _db_mode = 'sqlite'
            return 'sqlite', None
        raise e

def get_db_connection():
    """Returns a database connection based on active engine."""
    global _db_mode
    if _db_mode is None:
        _, probe = detect_db_connection()
        if probe is not None:
            probe.close()

    if _db_mode == 'mysql':
        try:
            return pymysql.connect(
                host=Config.DB_HOST,
                port=Config.DB_PORT,
                user=Config.DB_USER,
                password=Config.DB_PASSWORD,
                database=Config.DB_NAME,
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=True
            )
        except Exception:
            # Fallback if MySQL stopped unexpectedly
            raise
    else:
        return get_sqlite_connection()

def get_sqlite_connection():
    conn = sqlite3.connect(Config.SQLITE_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn

def dict_from_row(row):
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    return dict(row)

def query_db(query, params=(), one=False, commit=False):
    """
    Executes a parameterized query safely on either MySQL or SQLite.
    Automatically translates '%s' placeholders to '?' when using SQLite.
    Returns dictionaries for rows or lastrowid on INSERT with commit=True.
    """
    conn = get_db_connection()
    is_sqlite = (_db_mode == 'sqlite')

    if is_sqlite:
        # Translate MySQL %s placeholders to SQLite ?
        sqlite_query = query.replace("%s", "?")
        cursor = conn.cursor()
        try:
            cursor.execute(sqlite_query, params)
            if commit:
                conn.commit()
                last_id = cursor.lastrowid
                conn.close()
                return last_id
            rows = cursor.fetchall()
            conn.close()
            result = [dict_from_row(r) for r in rows]
            return result[0] if one and result else (None if one else result)
        except Exception as e:
            conn.close()
            raise e
    else:
        # MySQL
        cursor = conn.cursor()
        try:
            cursor.execute(query, params)
            if commit:
                conn.commit()
                last_id = cursor.lastrowid
                conn.close()
                return last_id
            rows = cursor.fetchall()
            conn.close()
            return rows[0] if one and rows else (None if one else rows)
        except Exception as e:
            conn.close()
            raise e

def get_active_db_type():
    global _db_mode
    if _db_mode is None:
        _, probe = detect_db_connection()
        if probe is not None:
            probe.close()
    return _db_mode
