
import sqlite3
import uuid
from pathlib import Path


# ==================================================
# DATABASE CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "orbit_memory.db"


# ==================================================
# DATABASE CONNECTION
# ==================================================

def get_connection():

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


# ==================================================
# INITIALIZE MEMORY DATABASE
# ==================================================

def initialize_memory_db():

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                conversation_id TEXT PRIMARY KEY,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (conversation_id)
                REFERENCES conversations(conversation_id)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS app_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        connection.commit()


# ==================================================
# CHECK CONVERSATION
# ==================================================

def conversation_exists(conversation_id):

    if not conversation_id:
        return False

    initialize_memory_db()

    with get_connection() as connection:

        row = connection.execute("""
            SELECT 1
            FROM conversations
            WHERE conversation_id = ?
        """, (conversation_id,)).fetchone()

    return row is not None


# ==================================================
# GET FALLBACK CONVERSATION
# ==================================================

def get_latest_conversation_id():

    initialize_memory_db()

    with get_connection() as connection:

        row = connection.execute("""
            SELECT conversation_id
            FROM conversations
            ORDER BY created_at DESC
            LIMIT 1
        """).fetchone()

    if row:
        return row["conversation_id"]

    return create_new_conversation()


# ==================================================
# ACTIVE CONVERSATION
# ==================================================

def get_active_conversation_id():

    initialize_memory_db()

    with get_connection() as connection:

        row = connection.execute("""
            SELECT value
            FROM app_state
            WHERE key = 'active_conversation_id'
        """).fetchone()

        if row:

            conversation_id = row["value"]

            exists = connection.execute("""
                SELECT 1
                FROM conversations
                WHERE conversation_id = ?
            """, (conversation_id,)).fetchone()

            if exists:
                return conversation_id

    # Recover if the stored active conversation is stale.
    conversation_id = get_latest_conversation_id()

    with get_connection() as connection:

        connection.execute("""
            INSERT OR REPLACE INTO app_state (key, value)
            VALUES ('active_conversation_id', ?)
        """, (conversation_id,))

        connection.commit()

    return conversation_id


# ==================================================
# CREATE NEW CONVERSATION
# ==================================================

def create_new_conversation():

    initialize_memory_db()

    conversation_id = str(uuid.uuid4())

    with get_connection() as connection:

        connection.execute("""
            INSERT INTO conversations (conversation_id)
            VALUES (?)
        """, (conversation_id,))

        connection.execute("""
            INSERT OR REPLACE INTO app_state (key, value)
            VALUES ('active_conversation_id', ?)
        """, (conversation_id,))

        connection.commit()

    return conversation_id


# ==================================================
# SWITCH ACTIVE CONVERSATION
# ==================================================

def switch_active_conversation(conversation_id):

    initialize_memory_db()

    # Check whether the requested conversation exists.
    if conversation_exists(conversation_id):

        with get_connection() as connection:

            connection.execute("""
                INSERT OR REPLACE INTO app_state (key, value)
                VALUES ('active_conversation_id', ?)
            """, (conversation_id,))

            connection.commit()

        return conversation_id

    # Recover instead of crashing when an old ID is selected.
    fallback_id = get_latest_conversation_id()

    with get_connection() as connection:

        connection.execute("""
            INSERT OR REPLACE INTO app_state (key, value)
            VALUES ('active_conversation_id', ?)
        """, (fallback_id,))

        connection.commit()

    return fallback_id


# ==================================================
# LIST SAVED CONVERSATIONS
# ==================================================

def list_conversations(limit=20):

    initialize_memory_db()

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT
                c.conversation_id,
                c.created_at,
                COUNT(m.id) AS message_count,
                MAX(m.created_at) AS last_message_at
            FROM conversations c
            LEFT JOIN messages m
                ON c.conversation_id = m.conversation_id
            GROUP BY c.conversation_id
            ORDER BY
                COALESCE(MAX(m.id), 0) DESC,
                c.created_at DESC
            LIMIT ?
        """, (limit,)).fetchall()

    return [dict(row) for row in rows]


# ==================================================
# SAVE MESSAGE
# ==================================================

def save_message(conversation_id, role, content):

    if role not in ["user", "assistant"]:
        raise ValueError("Unsupported message role.")

    initialize_memory_db()

    if not conversation_exists(conversation_id):
        raise ValueError("Cannot save message: conversation does not exist.")

    with get_connection() as connection:

        connection.execute("""
            INSERT INTO messages (
                conversation_id,
                role,
                content
            )
            VALUES (?, ?, ?)
        """, (conversation_id, role, content))

        connection.commit()


# ==================================================
# RETRIEVE CONVERSATION HISTORY
# ==================================================

def get_recent_messages(conversation_id, limit=20):

    initialize_memory_db()

    if not conversation_exists(conversation_id):
        return []

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT role, content
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (conversation_id, limit)).fetchall()

    return [
        {
            "role": row["role"],
            "content": row["content"]
        }
        for row in reversed(rows)
    ]


# ==================================================
# CLEAR CURRENT CONVERSATION
# ==================================================

def clear_conversation(conversation_id):

    initialize_memory_db()

    if not conversation_exists(conversation_id):
        return False

    with get_connection() as connection:

        connection.execute("""
            DELETE FROM messages
            WHERE conversation_id = ?
        """, (conversation_id,))

        connection.commit()

    return True
