
import sqlite3
import json
from pathlib import Path
from datetime import datetime, timezone


# ==================================================
# DATABASE CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "orbit_workflows.db"


# ==================================================
# DATABASE CONNECTION
# ==================================================

def get_connection():

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    return connection


# ==================================================
# INITIALIZE WORKFLOW DATABASE
# ==================================================

def initialize_workflow_db():

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS workflow_history (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                conversation_id TEXT,

                workflow_status TEXT,

                execution_time REAL DEFAULT 0,

                tool_calls INTEGER DEFAULT 0,

                retry_count INTEGER DEFAULT 0,

                result_json TEXT NOT NULL,

                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_workflow_conversation
            ON workflow_history(conversation_id)
        """)

        connection.commit()


# ==================================================
# SAVE WORKFLOW RESULT
# ==================================================

def save_workflow_result(result, conversation_id=None):

    if not isinstance(result, dict):
        raise ValueError("Workflow result must be a dictionary.")

    workflow_status = result.get(
        "workflow_status",
        "UNKNOWN"
    )

    execution_time = float(
        result.get("execution_time", 0) or 0
    )

    tool_calls = int(
        result.get("total_tool_calls", 0) or 0
    )

    retry_count = int(
        result.get("retry_count", 0) or 0
    )

    result_json = json.dumps(
        result,
        ensure_ascii=False,
        default=str
    )

    created_at = datetime.now(
        timezone.utc
    ).isoformat()

    with get_connection() as connection:

        cursor = connection.execute("""

            INSERT INTO workflow_history (

                conversation_id,
                workflow_status,
                execution_time,
                tool_calls,
                retry_count,
                result_json,
                created_at

            )

            VALUES (?, ?, ?, ?, ?, ?, ?)

        """, (
            conversation_id,
            workflow_status,
            execution_time,
            tool_calls,
            retry_count,
            result_json,
            created_at
        ))

        connection.commit()

        return cursor.lastrowid


# ==================================================
# GET RECENT WORKFLOW HISTORY
# ==================================================

def get_recent_workflow_results(
    limit=50,
    conversation_id=None
):

    with get_connection() as connection:

        if conversation_id:

            rows = connection.execute("""

                SELECT *
                FROM workflow_history
                WHERE conversation_id = ?
                ORDER BY id DESC
                LIMIT ?

            """, (
                conversation_id,
                limit
            )).fetchall()

        else:

            rows = connection.execute("""

                SELECT *
                FROM workflow_history
                ORDER BY id DESC
                LIMIT ?

            """, (
                limit,
            )).fetchall()

    results = []

    for row in rows:

        item = dict(row)

        try:

            item["result"] = json.loads(
                item["result_json"]
            )

        except (json.JSONDecodeError, TypeError):

            item["result"] = {}

        results.append(item)

    return results


# ==================================================
# GET LATEST WORKFLOW RESULT
# ==================================================

def get_latest_workflow_result(conversation_id=None):

    results = get_recent_workflow_results(
        limit=1,
        conversation_id=conversation_id
    )

    if not results:
        return None

    return results[0]


# ==================================================
# GET WORKFLOW STATISTICS
# ==================================================

def get_workflow_statistics(conversation_id=None):

    with get_connection() as connection:

        if conversation_id:

            row = connection.execute("""

                SELECT

                    COUNT(*) AS total,

                    SUM(
                        CASE
                            WHEN workflow_status = 'SUCCESS'
                            THEN 1 ELSE 0
                        END
                    ) AS successful,

                    SUM(
                        CASE
                            WHEN workflow_status = 'FAILED'
                            THEN 1 ELSE 0
                        END
                    ) AS failed,

                    AVG(execution_time) AS average_time

                FROM workflow_history

                WHERE conversation_id = ?

            """, (
                conversation_id,
            )).fetchone()

        else:

            row = connection.execute("""

                SELECT

                    COUNT(*) AS total,

                    SUM(
                        CASE
                            WHEN workflow_status = 'SUCCESS'
                            THEN 1 ELSE 0
                        END
                    ) AS successful,

                    SUM(
                        CASE
                            WHEN workflow_status = 'FAILED'
                            THEN 1 ELSE 0
                        END
                    ) AS failed,

                    AVG(execution_time) AS average_time

                FROM workflow_history

            """).fetchone()

    return {
        "total": row["total"] or 0,
        "successful": row["successful"] or 0,
        "failed": row["failed"] or 0,
        "average_time": round(
            row["average_time"] or 0,
            3
        )
    }
