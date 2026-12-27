
import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "orbit_approvals.db"


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_approval_db():

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tool_name TEXT NOT NULL,
                arguments TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                output TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                reviewed_at TEXT
            )
        """)

        connection.commit()


def create_approval(tool_name, arguments):

    initialize_approval_db()

    with get_connection() as connection:

        cursor = connection.execute("""
            INSERT INTO approvals (
                tool_name,
                arguments,
                status,
                created_at
            )
            VALUES (?, ?, 'PENDING', ?)
        """, (
            tool_name,
            json.dumps(arguments),
            datetime.now(timezone.utc).isoformat()
        ))

        connection.commit()

        return cursor.lastrowid


def get_pending_approvals():

    initialize_approval_db()

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT * FROM approvals
            WHERE status = 'PENDING'
            ORDER BY id DESC
        """).fetchall()

        return [dict(row) for row in rows]


def update_approval(approval_id, status, output=""):

    initialize_approval_db()

    with get_connection() as connection:

        connection.execute("""
            UPDATE approvals
            SET status = ?,
                output = ?,
                reviewed_at = ?
            WHERE id = ?
              AND status = 'PENDING'
        """, (
            status,
            str(output),
            datetime.now(timezone.utc).isoformat(),
            approval_id
        ))

        connection.commit()


def get_approval_history(limit=50):

    initialize_approval_db()

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT * FROM approvals
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()

        return [dict(row) for row in rows]
