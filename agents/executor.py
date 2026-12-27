
import time

from mcp_client.client import run_tool

from memory.audit_store import (
    initialize_audit_db,
    log_tool_execution
)


MAX_TOOL_CALLS = 5


# ==================================================
# FAILURE DETECTION
# ==================================================

def detect_tool_failure(output):
    """
    Detect common MCP, API and business-level failures.
    """

    if output is None:
        return True

    text = str(output).lower()

    failure_indicators = [
        "failed:",
        "execution failed:",
        "error:",
        "not found",
        "no task found",
        "invalid",
        "permission denied",
        "timeout",
        "timed out",
        "exception",
        "status=failed",
        "503",
        "502",
        "504",
        "429",
        "unavailable",
        "resource_exhausted",
        "rate limit",
        "connection reset",
        "internal server error"
    ]

    return any(
        indicator in text
        for indicator in failure_indicators
    )


# ==================================================
# AUDIT HELPER
# ==================================================

def record_execution(
    tool_name,
    arguments,
    output,
    status,
    execution_time
):
    """
    Save execution details without allowing audit failures
    to change the actual MCP execution result.
    """

    try:

        initialize_audit_db()

        log_tool_execution(
            tool_name=tool_name,
            arguments=arguments,
            output=output,
            status=status,
            execution_time=execution_time,
            source="agent"
        )

        return None

    except Exception as error:

        return str(error)


# ==================================================
# SINGLE TOOL EXECUTION
# ==================================================

def execute_single_tool(call, index=0):
    """
    Execute one MCP tool and record its result.
    """

    tool_name = "unknown"
    arguments = {}

    start_time = time.perf_counter()

    try:

        if not isinstance(call, dict):
            raise ValueError(
                "Tool call must be a dictionary."
            )

        tool_name = call.get("name", "unknown")
        arguments = call.get("arguments", {})

        if not isinstance(arguments, dict):
            raise ValueError(
                "Tool arguments must be a dictionary."
            )

        if not tool_name or tool_name == "unknown":
            raise ValueError(
                "Tool name is missing."
            )

        # Execute the actual MCP tool.
        result = run_tool(
            tool_name,
            arguments
        )

        execution_time = (
            time.perf_counter() - start_time
        )

        status = (
            "FAILED"
            if detect_tool_failure(result)
            else "SUCCESS"
        )

        # Audit logging is independent of tool execution.
        audit_error = record_execution(
            tool_name,
            arguments,
            result,
            status,
            execution_time
        )

        output = (
            f"{tool_name}: {result} "
            f"[STATUS={status}, "
            f"TIME={execution_time:.2f}s]"
        )

        if audit_error:
            output += (
                f" [AUDIT WARNING: {audit_error}]"
            )

        return output

    except Exception as error:

        execution_time = (
            time.perf_counter() - start_time
        )

        error_message = (
            f"Execution failed: {str(error)}"
        )

        audit_error = record_execution(
            tool_name,
            arguments,
            error_message,
            "FAILED",
            execution_time
        )

        output = (
            f"{tool_name}: {error_message} "
            f"[STATUS=FAILED, "
            f"TIME={execution_time:.2f}s]"
        )

        if audit_error:
            output += (
                f" [AUDIT WARNING: {audit_error}]"
            )

        return output


# ==================================================
# PLAN EXECUTION
# ==================================================

def execute_plan(tool_calls):
    """
    Execute up to MAX_TOOL_CALLS MCP calls sequentially.
    Return execution result strings.
    """

    if not tool_calls:
        return []

    execution_results = []

    for index, call in enumerate(
        tool_calls[:MAX_TOOL_CALLS]
    ):

        result = execute_single_tool(
            call,
            index
        )

        execution_results.append(result)

    return execution_results
