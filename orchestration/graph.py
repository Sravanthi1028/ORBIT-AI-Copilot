
import time
import asyncio

from langgraph.graph import StateGraph, END

from orchestration.state import OrbitState

from agents.planner import create_plan
from agents.executor import detect_tool_failure
from agents.evaluator import evaluate_execution
from agents.supervisor import generate_response

from mcp_client.client import get_tools
from a2a_layer.a2a_client import delegate_to_executor


# ==================================================
# CONFIGURATION
# ==================================================

MAX_RETRIES = 2
RETRY_BASE_DELAY = 1.0

SIDE_EFFECT_TOOLS = {
    "create_task",
    "complete_task"
}


# ==================================================
# A2A RESPONSE HANDLING
# ==================================================

def extract_a2a_results(response):

    # Handle a possible response wrapper.
    payload = getattr(response, "root", response)

    # Handle a possible task wrapper.
    task = getattr(payload, "task", None)

    if task is not None:
        payload = task

    # Check A2A task status.
    status = getattr(payload, "status", None)

    if status is not None:

        task_state = getattr(status, "state", "")
        state_name = str(
            getattr(task_state, "value", task_state)
        ).upper()

        if "FAILED" in state_name:
            message = getattr(status, "message", None)
            raise RuntimeError(
                f"A2A Executor failed: {message or state_name}"
            )

    # Extract artifacts returned by the A2A Executor.
    artifacts = getattr(payload, "artifacts", None) or []

    extracted_text = []

    for artifact in artifacts:

        for part in getattr(artifact, "parts", []):

            part_content = getattr(part, "root", part)
            part_text = getattr(part_content, "text", None)

            if part_text:
                extracted_text.append(part_text)

    if not extracted_text:
        raise RuntimeError(
            "A2A Executor returned no execution artifacts."
        )

    results = []

    for content in extracted_text:

        try:
            parsed = __import__("json").loads(content)

            if isinstance(parsed, list):
                results.extend(parsed)
            else:
                results.append(str(parsed))

        except (ValueError, TypeError):
            results.append(content)

    return results


def execute_through_a2a(tool_calls):

    # LangGraph invokes this synchronous function.
    # A2A client communication is asynchronous.
    response = asyncio.run(
        delegate_to_executor(tool_calls)
    )

    return extract_a2a_results(response)


# ==================================================
# FAILURE CLASSIFICATION
# ==================================================

def classify_failure(results):

    text = " ".join(
        str(result).lower()
        for result in results
    )

    permanent_indicators = [
        "invalid",
        "not found",
        "no task found",
        "unknown tool",
        "permission denied"
    ]

    transient_indicators = [
        "503",
        "502",
        "504",
        "429",
        "unavailable",
        "resource_exhausted",
        "high demand",
        "rate limit",
        "too many requests",
        "temporarily",
        "temporary",
        "timed out",
        "timeout",
        "connection reset",
        "connection error",
        "internal server error",
        "overloaded",
        "service unavailable"
    ]

    if any(
        item in text
        for item in permanent_indicators
    ):
        return "permanent"

    if any(
        item in text
        for item in transient_indicators
    ):
        return "retryable"

    return "permanent"


# ==================================================
# SUPERVISOR NODE
# ==================================================

def supervisor_node(state: OrbitState):

    trace = list(state.get("agent_trace", []))

    trace.append(
        "Supervisor: Received and coordinated user request."
    )

    return {
        "agent_trace": trace
    }


# ==================================================
# PLANNER NODE
# ==================================================

def planner_node(state: OrbitState):

    trace = list(state.get("agent_trace", []))

    trace.append(
        "Planner: Analyzing request and creating execution plan."
    )

    try:

        available_tools = get_tools()

        planning_input = state["user_input"]

        if state.get("last_error"):

            planning_input += (
                "\nPrevious execution issue: "
                + state["last_error"]
                + "\nCreate a corrected plan. "
                "Do not repeat actions already completed."
            )

        plan_data = create_plan(
            planning_input,
            available_tools,
            state.get("conversation_history", [])
        )

        if not isinstance(plan_data, dict):
            raise ValueError(
                "Planner returned an invalid response."
            )

        proposed_calls = plan_data.get(
            "tool_calls", []
        )

        if not isinstance(proposed_calls, list):
            raise ValueError(
                "Planner tool_calls must be a list."
            )

        completed_actions = state.get(
            "completed_actions", []
        )

        filtered_calls = []

        for call in proposed_calls:

            if not isinstance(call, dict):
                continue

            name = call.get("name")
            arguments = call.get("arguments", {})

            action = {
                "name": name,
                "arguments": arguments
            }

            if (
                state.get("retry_count", 0) > 0
                and name in SIDE_EFFECT_TOOLS
                and action in completed_actions
            ):

                trace.append(
                    f"Planner: Skipped previously completed "
                    f"action: {name}."
                )

                continue

            filtered_calls.append(call)

        trace.append(
            f"Planner: Prepared {len(filtered_calls)} tool call(s)."
        )

        if not filtered_calls:

            trace.append(
                "Planner: No MCP tools required for this request."
            )

            return {
                "intent": plan_data.get("intent", ""),
                "plan": plan_data.get("plan", []),
                "tool_calls": [],
                "execution_results": [],
                "evaluation": "NOT_REQUIRED",
                "failure_type": "",
                "last_error": "",
                "agent_trace": trace
            }

        return {
            "intent": plan_data.get("intent", ""),
            "plan": plan_data.get("plan", []),
            "tool_calls": filtered_calls,
            "execution_results": [],
            "evaluation": "",
            "failure_type": "",
            "last_error": "",
            "agent_trace": trace
        }

    except Exception as error:

        error_text = str(error)

        failure_type = classify_failure([
            error_text
        ])

        trace.append(
            f"Planner error: {error_text}"
        )

        trace.append(
            f"Planner: Error classified as {failure_type}."
        )

        return {
            "intent": "Planning failed",
            "plan": [],
            "tool_calls": [],
            "execution_results": [
                f"Planning failed: {error_text}"
            ],
            "evaluation": "FAILURE",
            "failure_type": failure_type,
            "last_error": error_text,
            "agent_trace": trace
        }


# ==================================================
# A2A EXECUTOR NODE
# ==================================================

def executor_node(state: OrbitState):

    trace = list(state.get("agent_trace", []))

    trace.append(
        "Executor: Delegating planned tool calls to ORBIT A2A Executor Agent."
    )

    calls = state.get("tool_calls", [])

    try:

        # Delegate execution through A2A.
        # The A2A Executor Agent invokes the existing MCP tools.
        trace.append(
            "A2A: Sending execution task to remote Executor Agent."
        )

        results = execute_through_a2a(calls)

        trace.append(
            "A2A: Executor Agent returned execution artifacts."
        )

        completed_actions = list(
            state.get("completed_actions", [])
        )

        for call, result in zip(calls, results):

            name = call.get("name")
            arguments = call.get("arguments", {})

            if (
                name in SIDE_EFFECT_TOOLS
                and not detect_tool_failure(result)
            ):

                action = {
                    "name": name,
                    "arguments": arguments
                }

                if action not in completed_actions:
                    completed_actions.append(action)

        previous_count = state.get(
            "total_tool_calls", 0
        )

        current_count = len(results)

        trace.append(
            f"Executor: Processed {current_count} tool result(s) through A2A."
        )

        return {
            "execution_results": results,
            "completed_actions": completed_actions,
            "total_tool_calls": (
                previous_count + current_count
            ),
            "agent_trace": trace
        }

    except Exception as error:

        error_text = str(error)

        trace.append(
            f"A2A Executor error: {error_text}"
        )

        return {
            "execution_results": [
                f"Execution failed: {error_text}"
            ],
            "failure_type": classify_failure([
                error_text
            ]),
            "last_error": error_text,
            "agent_trace": trace
        }


# ==================================================
# EVALUATOR NODE
# ==================================================

def evaluator_node(state: OrbitState):

    trace = list(state.get("agent_trace", []))

    try:

        verdict = evaluate_execution(
            state.get("user_input", ""),
            state.get("tool_calls", []),
            state.get("execution_results", [])
        )

        if verdict not in ("SUCCESS", "FAILURE"):
            verdict = "FAILURE"

    except Exception as error:

        verdict = "FAILURE"

        trace.append(
            f"Evaluator error: {str(error)}"
        )

    trace.append(
        f"Evaluator: Workflow status = {verdict}."
    )

    return {
        "evaluation": verdict,
        "agent_trace": trace
    }


# ==================================================
# PLANNER ROUTING
# ==================================================

def planner_decision(state: OrbitState):

    if state.get("tool_calls"):
        return "executor"

    if (
        state.get("failure_type") == "retryable"
        and state.get("retry_count", 0) < MAX_RETRIES
    ):
        return "retry"

    return "response"


# ==================================================
# RETRY DECISION
# ==================================================

def retry_decision(state: OrbitState):

    if state.get("evaluation") == "SUCCESS":
        return "response"

    if state.get("evaluation") == "NOT_REQUIRED":
        return "response"

    failure_type = state.get("failure_type")

    if failure_type == "permanent":
        return "response"

    if state.get("retry_count", 0) >= MAX_RETRIES:
        return "response"

    return "retry"


# ==================================================
# RETRY NODE
# ==================================================

def retry_node(state: OrbitState):

    retry_count = (
        state.get("retry_count", 0) + 1
    )

    trace = list(
        state.get("agent_trace", [])
    )

    results = state.get(
        "execution_results", []
    )

    failure_type = (
        state.get("failure_type")
        or classify_failure(results)
    )

    delay = RETRY_BASE_DELAY * (
        2 ** (retry_count - 1)
    )

    trace.append(
        f"Supervisor: Recovery attempt "
        f"{retry_count}/{MAX_RETRIES}."
    )

    trace.append(
        f"Supervisor: Failure classified as {failure_type}."
    )

    trace.append(
        f"Supervisor: Waiting {delay:.1f}s before retry."
    )

    time.sleep(delay)

    return {
        "retry_count": retry_count,
        "last_error": " | ".join(
            str(result)
            for result in results
        ),
        "failure_type": failure_type,
        "evaluation": "",
        "agent_trace": trace
    }


# ==================================================
# RESPONSE NODE
# ==================================================

def response_node(state: OrbitState):

    trace = list(
        state.get("agent_trace", [])
    )

    trace.append(
        "Supervisor: Generating final response."
    )

    try:

        answer = generate_response(
            state.get("user_input", ""),
            state.get("intent", ""),
            state.get("plan", []),
            state.get("execution_results", []),
            state.get("evaluation", ""),
            state.get("conversation_history", [])
        )

        return {
            "response": answer,
            "agent_trace": trace
        }

    except Exception as error:

        trace.append(
            f"Response generation error: {str(error)}"
        )

        return {
            "response": (
                "I encountered an error generating the final "
                "response. Execution results: "
                + " | ".join(
                    str(item)
                    for item in state.get(
                        "execution_results", []
                    )
                )
            ),
            "agent_trace": trace
        }


# ==================================================
# BUILD LANGGRAPH WORKFLOW
# ==================================================

def build_orbit_graph():

    workflow = StateGraph(OrbitState)

    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("executor", executor_node)
    workflow.add_node("evaluator", evaluator_node)
    workflow.add_node("retry", retry_node)
    workflow.add_node("response", response_node)

    workflow.set_entry_point("supervisor")

    workflow.add_edge(
        "supervisor",
        "planner"
    )

    workflow.add_conditional_edges(
        "planner",
        planner_decision,
        {
            "executor": "executor",
            "retry": "retry",
            "response": "response"
        }
    )

    workflow.add_edge(
        "executor",
        "evaluator"
    )

    workflow.add_conditional_edges(
        "evaluator",
        retry_decision,
        {
            "retry": "retry",
            "response": "response"
        }
    )

    workflow.add_edge(
        "retry",
        "planner"
    )

    workflow.add_edge(
        "response",
        END
    )

    return workflow.compile()


# ==================================================
# INITIALIZE GRAPH
# ==================================================

orbit_graph = build_orbit_graph()


# ==================================================
# PUBLIC ENTRY POINT
# ==================================================

def run_orbit(
    user_input,
    conversation_history=None
):

    start_time = time.perf_counter()

    initial_state = {
        "user_input": user_input,
        "intent": "",
        "plan": [],
        "tool_calls": [],
        "execution_results": [],
        "response": "",
        "agent_trace": [],
        "next_action": "",
        "evaluation": "",
        "retry_count": 0,
        "last_error": "",
        "failure_type": "",
        "completed_actions": [],
        "conversation_history": (
            conversation_history or []
        ),
        "execution_time": 0.0,
        "workflow_status": "RUNNING",
        "total_tool_calls": 0
    }

    try:

        result = orbit_graph.invoke(
            initial_state
        )

        elapsed = (
            time.perf_counter() - start_time
        )

        result["execution_time"] = round(
            elapsed, 3
        )

        result["total_tool_calls"] = result.get(
            "total_tool_calls", 0
        )

        evaluation = result.get(
            "evaluation", ""
        )

        if evaluation in (
            "SUCCESS",
            "NOT_REQUIRED"
        ):

            result["workflow_status"] = "SUCCESS"

        else:

            result["workflow_status"] = "FAILED"

        result["agent_trace"] = (
            result.get("agent_trace", [])
            + [
                f"Monitor: Workflow completed in "
                f"{elapsed:.2f} seconds."
            ]
        )

        return result

    except Exception as error:

        elapsed = (
            time.perf_counter() - start_time
        )

        return {
            **initial_state,
            "response": (
                "ORBIT encountered a workflow error: "
                + str(error)
            ),
            "evaluation": "FAILURE",
            "workflow_status": "FAILED",
            "execution_time": round(
                elapsed, 3
            ),
            "agent_trace": [
                "Supervisor: Workflow started.",
                f"System error: {str(error)}"
            ]
        }
