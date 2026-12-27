
from typing import TypedDict, Any


class OrbitState(TypedDict, total=False):

    # User request
    user_input: str
    conversation_history: list[dict[str, str]]

    # Planning
    intent: str
    plan: list[str]
    tool_calls: list[dict[str, Any]]

    # Execution
    execution_results: list[str]
    completed_actions: list[dict[str, Any]]

    # Agent response
    response: str

    # Agent monitoring
    agent_trace: list[str]
    next_action: str
    evaluation: str

    # Recovery
    retry_count: int
    last_error: str
    failure_type: str

    # Performance monitoring
    execution_time: float
    workflow_status: str
    total_tool_calls: int
