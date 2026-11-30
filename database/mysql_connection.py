"""MySQL connection layer (PyMySQL). One connection per request, stored in flask.g."""
from contextlib import contextmanager

import pymysql
from flask import g

from config import Config


def get_db():
    if "db" not in g:
        g.db = pymysql.connect(
            host=Config.MYSQL_HOST, port=Config.MYSQL_PORT, user=Config.MYSQL_USER,
            password=Config.MYSQL_PASSWORD, database=Config.MYSQL_DB, charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor, autocommit=True,
        )
    return g.db


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def fetch_all(sql, args=None):
    with get_db().cursor() as cur:
        cur.execute(sql, args or None)
        return cur.fetchall()


def fetch_one(sql, args=None):
    with get_db().cursor() as cur:
        cur.execute(sql, args or None)
        return cur.fetchone()


def execute(sql, args=None):
    """Single auto-committed statement. Returns lastrowid."""
    with get_db().cursor() as cur:
        cur.execute(sql, args or None)
        return cur.lastrowid


@contextmanager
def transaction():
    """START TRANSACTION ... COMMIT, or ROLLBACK if anything raises."""
    conn = get_db()
    conn.autocommit(False)
    try:
        with conn.cursor() as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit(True)
