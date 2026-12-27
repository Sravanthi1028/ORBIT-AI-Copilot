
import ast
import operator
import sqlite3
from pathlib import Path
from mcp.server.fastmcp import FastMCP

# --------------------------------------------------
# MCP SERVER INITIALIZATION
# --------------------------------------------------

mcp = FastMCP("ORBIT MCP Tool Server")

DB_PATH = Path(__file__).resolve().parent.parent / "orbit_tasks.db"


# --------------------------------------------------
# SAFE MATHEMATICAL OPERATIONS
# --------------------------------------------------

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_calculate(expression):

    def evaluate(node):

        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value

        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:

            left = evaluate(node.left)
            right = evaluate(node.right)

            if isinstance(node.op, ast.Pow) and abs(right) > 10:
                raise ValueError("Exponent too large")

            return OPERATORS[type(node.op)](left, right)

        if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](
                evaluate(node.operand)
            )

        raise ValueError("Unsupported mathematical expression")

    if len(expression) > 100:
        raise ValueError("Expression is too long")

    return evaluate(
        ast.parse(expression, mode="eval").body
    )


# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------

def initialize_database():

    with sqlite3.connect(DB_PATH) as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                status TEXT DEFAULT 'Pending'
            )
        """)


# --------------------------------------------------
# TOOL 1: CALCULATOR
# --------------------------------------------------

@mcp.tool()
def calculate(expression: str) -> str:
    """Safely calculate a mathematical expression."""

    try:

        result = safe_calculate(expression)

        return f"Calculation result: {result}"

    except Exception as error:

        return f"Calculation error: {error}"


# --------------------------------------------------
# TOOL 2: CREATE TASK
# --------------------------------------------------

@mcp.tool()
def create_task(title: str) -> str:
    """Create a new task in the ORBIT task database."""

    if not title.strip():
        return "Task title cannot be empty."

    initialize_database()

    with sqlite3.connect(DB_PATH) as conn:

        cursor = conn.execute(
            "INSERT INTO tasks (title) VALUES (?)",
            (title.strip(),)
        )

        task_id = cursor.lastrowid

    return f"Task created successfully. Task ID: {task_id}"


# --------------------------------------------------
# TOOL 3: LIST TASKS
# --------------------------------------------------

@mcp.tool()
def list_tasks() -> str:
    """List all tasks stored in the ORBIT database."""

    initialize_database()

    with sqlite3.connect(DB_PATH) as conn:

        rows = conn.execute("""
            SELECT id, title, status
            FROM tasks
            ORDER BY id DESC
        """).fetchall()

    if not rows:
        return "No tasks found."

    return "\n".join(
        f"ID: {row[0]} | Task: {row[1]} | Status: {row[2]}"
        for row in rows
    )


# --------------------------------------------------
# TOOL 4: COMPLETE TASK
# --------------------------------------------------

@mcp.tool()
def complete_task(task_id: int) -> str:
    """Mark a task as completed using its ID."""

    initialize_database()

    with sqlite3.connect(DB_PATH) as conn:

        cursor = conn.execute(
            """
            UPDATE tasks
            SET status = 'Completed'
            WHERE id = ?
            """,
            (task_id,)
        )

    if cursor.rowcount == 0:
        return f"No task found with ID {task_id}."

    return f"Task {task_id} marked as completed."


# --------------------------------------------------
# TOOL 5: TASK ANALYTICS
# --------------------------------------------------

@mcp.tool()
def get_task_analytics() -> str:
    """Return task statistics for the ORBIT dashboard."""

    initialize_database()

    with sqlite3.connect(DB_PATH) as conn:

        total = conn.execute(
            "SELECT COUNT(*) FROM tasks"
        ).fetchone()[0]

        completed = conn.execute(
            """
            SELECT COUNT(*)
            FROM tasks
            WHERE status = 'Completed'
            """
        ).fetchone()[0]

        pending = conn.execute(
            """
            SELECT COUNT(*)
            FROM tasks
            WHERE status = 'Pending'
            """
        ).fetchone()[0]

    return (
        f"Total Tasks: {total}\n"
        f"Completed Tasks: {completed}\n"
        f"Pending Tasks: {pending}"
    )


# --------------------------------------------------
# START MCP SERVER
# --------------------------------------------------

if __name__ == "__main__":
    mcp.run(transport="stdio")
