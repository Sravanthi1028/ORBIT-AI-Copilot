
import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "orbit_audit.db"


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_audit_db():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS execution_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tool_name TEXT NOT NULL,
                arguments TEXT,
                output TEXT,
                status TEXT NOT NULL,
                execution_time REAL DEFAULT 0,
                timestamp TEXT NOT NULL,
                source TEXT DEFAULT 'manual'
            )
        """)

        # Add source column to databases created by the earlier version.
        columns = [
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(execution_audit)"
            ).fetchall()
        ]

        if "source" not in columns:
            connection.execute("""
                ALTER TABLE execution_audit
                ADD COLUMN source TEXT DEFAULT 'manual'
            """)

        connection.commit()


def log_tool_execution(
    tool_name,
    arguments,
    output,
    status,
    execution_time=0,
    source="manual"
):
    initialize_audit_db()

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO execution_audit (
                tool_name,
                arguments,
                output,
                status,
                execution_time,
                timestamp,
                source
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            tool_name,
            json.dumps(arguments, default=str),
            str(output),
            status,
            float(execution_time),
            timestamp,
            source
        ))

        connection.commit()


def get_recent_audit_logs(limit=50):
    initialize_audit_db()

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM execution_audit
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()

        return [dict(row) for row in rows]


def get_audit_statistics():
    initialize_audit_db()

    with get_connection() as connection:
        row = connection.execute("""
            SELECT
                COUNT(*) AS total,
                SUM(
                    CASE WHEN status = 'SUCCESS' THEN 1 ELSE 0 END
                ) AS successful,
                SUM(
                    CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END
                ) AS failed
            FROM execution_audit
        """).fetchone()

        return {
            "total": row["total"] or 0,
            "successful": row["successful"] or 0,
            "failed": row["failed"] or 0
        }
