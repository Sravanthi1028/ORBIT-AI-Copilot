
import streamlit as st
import re
import json
import time
import pandas as pd

from orchestration.graph import run_orbit
from mcp_client.client import run_tool, get_tools

from memory.conversation_store import (
    initialize_memory_db,
    get_active_conversation_id,
    create_new_conversation,
    save_message,
    get_recent_messages,
    list_conversations,
    switch_active_conversation,
    conversation_exists,
    get_latest_conversation_id
)

from memory.audit_store import (
    initialize_audit_db,
    log_tool_execution,
    get_recent_audit_logs,
    get_audit_statistics
)

from memory.approval_store import (
    initialize_approval_db,
    create_approval,
    get_pending_approvals,
    update_approval,
    get_approval_history
)

from memory.workflow_store import (
    initialize_workflow_db,
    save_workflow_result as persist_workflow_result,
    get_recent_workflow_results,
    get_latest_workflow_result as get_persisted_latest_workflow,
    get_workflow_statistics
)

from analytics.performance import get_performance_data


# ==================================================
# PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="ORBIT | Enterprise AI Copilot",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==================================================
# CUSTOM CSS
# ==================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {
    --bg: #090b13;
    --panel: #111522;
    --border: #242a3b;
    --muted: #8992a8;
    --accent: #9275ff;
}

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.stApp {
    background:
        radial-gradient(ellipse at 80% 0%, #24204a 0%, transparent 35%),
        var(--bg);
    color: #f5f5ff;
}

header[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    max-width: 1150px;
    padding-top: 2rem;
    padding-bottom: 2rem;
}

[data-testid="stSidebar"] {
    background: #0d101a;
    border-right: 1px solid var(--border);
}

.brand {
    font-size: 29px;
    font-weight: 800;
    letter-spacing: 3px;
    color: white;
}

.brand span {
    color: var(--accent);
}

.tagline {
    font-size: 10px;
    letter-spacing: 2px;
    color: var(--muted);
}

.metric {
    background: #111522;
    border: 1px solid var(--border);
    border-radius: 15px;
    padding: 18px;
    min-height: 105px;
}

.metric-label {
    color: var(--muted);
    font-size: 11px;
    letter-spacing: 1px;
}

.metric-value {
    font-size: 25px;
    font-weight: 800;
    color: white;
    margin-top: 8px;
}

.section-title {
    font-size: 18px;
    font-weight: 700;
    margin: 25px 0 13px;
    color: white;
}

.agent-card {
    background: #111522;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 13px;
    margin: 8px 0;
    font-size: 12px;
    color: #dce1f0;
}

.task-card {
    background: #111522;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px;
    margin-bottom: 9px;
    color: #dce1f0;
    font-size: 13px;
}

.footer {
    text-align: center;
    color: #727b91;
    font-size: 11px;
    padding: 25px;
}

.stButton button {
    background: linear-gradient(100deg, #7858ed, #537eea);
    color: white;
    border: none;
    border-radius: 10px;
    font-weight: 600;
}

.stButton button:hover {
    border: 1px solid #a995ff;
    color: white;
}

div[data-testid="stChatMessage"] {
    background: #111522;
    border: 1px solid var(--border);
    border-radius: 15px;
}

div[data-testid="stChatInput"] {
    border-color: #454064;
}
</style>
""", unsafe_allow_html=True)


# ==================================================
# DATABASE INITIALIZATION
# ==================================================

initialize_memory_db()
initialize_audit_db()
initialize_approval_db()
initialize_workflow_db()


# ==================================================
# SESSION STATE INITIALIZATION
# ==================================================

if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = get_active_conversation_id()

if "messages" not in st.session_state:
    st.session_state.messages = get_recent_messages(
        st.session_state.conversation_id,
        limit=100
    )

if "traces" not in st.session_state:
    st.session_state.traces = []

if "last_orbit_result" not in st.session_state:
    st.session_state.last_orbit_result = None

if "conversation_selector" not in st.session_state:
    st.session_state.conversation_selector = st.session_state.conversation_id

if "mcp_tool_outputs" not in st.session_state:
    st.session_state.mcp_tool_outputs = {}


# ==================================================
# CONVERSATION RECOVERY
# ==================================================

def recover_active_conversation():

    current_id = st.session_state.get("conversation_id")

    if conversation_exists(current_id):
        return current_id

    try:
        active_id = get_active_conversation_id()

        if conversation_exists(active_id):
            return active_id

    except Exception:
        pass

    try:
        latest_id = get_latest_conversation_id()

        if conversation_exists(latest_id):
            return latest_id

    except Exception:
        pass

    return create_new_conversation()


recovered_id = recover_active_conversation()

if recovered_id != st.session_state.conversation_id:

    st.session_state.conversation_id = recovered_id

    st.session_state.messages = get_recent_messages(
        recovered_id,
        limit=100
    )

    st.session_state.traces = []
    st.session_state.last_orbit_result = None

st.session_state.conversation_selector = (
    st.session_state.conversation_id
)


# ==================================================
# CONFIGURATION
# ==================================================

SENSITIVE_TOOLS = {
    "create_task",
    "complete_task"
}


# ==================================================
# HELPER FUNCTIONS
# ==================================================

def detect_tool_failure(output):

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


def get_analytics():

    try:

        result = run_tool("get_task_analytics", {})
        values = {}

        for line in str(result).splitlines():

            match = re.match(
                r"([^:]+):\s*(\d+)",
                line
            )

            if match:
                values[match.group(1).strip()] = int(match.group(2))

        return {
            "total": values.get("Total Tasks", 0),
            "completed": values.get("Completed Tasks", 0),
            "pending": values.get("Pending Tasks", 0)
        }

    except Exception:

        return {
            "total": 0,
            "completed": 0,
            "pending": 0
        }


def format_conversation(conversation_id, conversation_lookup):

    conversation = conversation_lookup.get(conversation_id, {})
    count = conversation.get("message_count", 0)

    return f"Conversation {conversation_id[:8]} · {count} messages"


def get_latest_workflow_result():

    conversation_id = st.session_state.get("conversation_id")

    try:

        saved = get_persisted_latest_workflow(
            conversation_id=conversation_id
        )

        if saved and saved.get("result"):
            return saved["result"]

    except Exception as error:

        st.warning(
            f"Could not load saved workflow history: {error}"
        )

    result = st.session_state.get("last_orbit_result")

    if result:
        return result

    traces = st.session_state.get("traces", [])

    return traces[-1] if traces else None


# ==================================================
# UPDATED WORKFLOW PERSISTENCE
# ==================================================

def save_workflow_result(result):

    if not isinstance(result, dict):
        st.error("Workflow persistence failed: invalid result format.")
        return False

    # Preserve the latest result in the current Streamlit session.
    st.session_state.last_orbit_result = result

    st.session_state.traces.append(result.copy())
    st.session_state.traces = st.session_state.traces[-50:]

    # Always use the current conversation ID.
    conversation_id = st.session_state.get("conversation_id")

    if not conversation_id:
        st.error("Workflow persistence failed: conversation ID is missing.")
        return False

    try:

        # Save the workflow into SQLite.
        saved_id = persist_workflow_result(
            result,
            conversation_id=conversation_id
        )

        # Immediately retrieve the latest saved record.
        saved_record = get_persisted_latest_workflow(
            conversation_id=conversation_id
        )

        # Verify that the retrieved record is the one just inserted.
        if (
            saved_record
            and saved_record.get("id") == saved_id
            and saved_record.get("conversation_id") == conversation_id
        ):

            st.success(
                f"Workflow saved successfully | "
                f"ID: {saved_id} | "
                f"Conversation: {conversation_id[:8]}"
            )

            return True

        st.error(
            "Workflow was inserted, but verification failed. "
            f"Saved ID: {saved_id} | "
            f"Conversation: {conversation_id}"
        )

        return False

    except Exception as error:

        st.error(
            f"Workflow persistence error: {error}"
        )

        return False


def log_manual_execution(
    tool_name,
    arguments,
    output,
    execution_time,
    status
):

    log_tool_execution(
        tool_name=tool_name,
        arguments=arguments,
        output=output,
        status=status,
        execution_time=execution_time,
        source="manual"
    )


# ==================================================
# CONVERSATION MANAGEMENT
# ==================================================

def load_selected_conversation():

    requested_id = st.session_state.get("conversation_selector")

    if not requested_id:
        return

    try:

        actual_id = switch_active_conversation(requested_id)

        if not conversation_exists(actual_id):
            actual_id = create_new_conversation()

        st.session_state.conversation_id = actual_id
        st.session_state.conversation_selector = actual_id

        st.session_state.messages = get_recent_messages(
            actual_id,
            limit=100
        )

        st.session_state.traces = []
        st.session_state.last_orbit_result = None

    except Exception as error:

        st.session_state.conversation_error = str(error)

        fallback_id = recover_active_conversation()

        st.session_state.conversation_id = fallback_id
        st.session_state.conversation_selector = fallback_id

        st.session_state.messages = get_recent_messages(
            fallback_id,
            limit=100
        )

        st.session_state.traces = []
        st.session_state.last_orbit_result = None


# ==================================================
# AGENT MONITOR
# ==================================================

def render_agent_monitor():

    st.markdown("---")
    st.markdown("## ◈ Agent Monitor")

    st.caption(
        "Monitor the latest multi-agent workflow execution."
    )

    result = get_latest_workflow_result()

    if not result:

        st.info(
            "No workflow execution has been recorded "
            "for this conversation yet."
        )

        return

    status = result.get("workflow_status", "UNKNOWN")
    execution_time = result.get("execution_time", 0)
    tool_count = result.get("total_tool_calls", 0)
    retry_count = result.get("retry_count", 0)

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("WORKFLOW STATUS", status)
    c2.metric("EXECUTION TIME", f"{execution_time:.2f}s")
    c3.metric("TOOL CALLS", tool_count)
    c4.metric("RECOVERY ATTEMPTS", retry_count)

    st.divider()
    st.markdown("### Agent Activity")

    agent_names = [
        ("Supervisor", "Request coordination"),
        ("Planner", "Intent analysis and planning"),
        ("Executor", "MCP tool execution"),
        ("Evaluator", "Execution validation")
    ]

    trace = result.get("agent_trace", [])

    columns = st.columns(4)

    for column, (name, description) in zip(columns, agent_names):

        executed = any(
            name.lower() in str(event).lower()
            for event in trace
        )

        with column:

            with st.container(border=True):

                st.markdown(f"**{name} Agent**")
                st.caption(description)

                if executed:
                    st.success("● EXECUTED")
                else:
                    st.info("○ WAITING")

    st.markdown("### Execution Trace")

    if trace:

        for event in trace:

            st.markdown(
                f'<div class="agent-card">◈ {event}</div>',
                unsafe_allow_html=True
            )

    else:
        st.info("No execution trace available.")

    st.markdown("### Planner Execution Plan")

    plan = result.get("plan", [])

    if plan:

        for index, step in enumerate(plan, start=1):
            st.markdown(f"**{index}.** {step}")

    else:
        st.caption("No execution plan generated.")

    st.markdown("### Selected MCP Tools")

    tool_calls = result.get("tool_calls", [])

    if tool_calls:

        for tool in tool_calls:

            with st.expander(
                f"⚙️ {tool.get('name', 'Unknown tool')}"
            ):
                st.json(tool.get("arguments", {}))

    else:
        st.info("No MCP tools were required.")

    st.markdown("### Actual Tool Execution Results")

    execution_results = result.get("execution_results", [])

    if execution_results:

        for item in execution_results:

            if detect_tool_failure(item):
                st.error(str(item))
            else:
                st.code(str(item), language="text")

    else:
        st.info("No tool execution results.")

    st.markdown("### Evaluator Verdict")

    verdict = result.get("evaluation", "NOT EVALUATED")

    if verdict == "SUCCESS":
        st.success("✓ Workflow evaluation successful.")

    elif verdict == "NOT_REQUIRED":
        st.info("No tool execution was required.")

    else:
        st.warning(f"Workflow evaluation: {verdict}")


# ==================================================
# SIDEBAR
# ==================================================

with st.sidebar:

    st.markdown("""
    <div style="padding:12px 4px 28px">
        <div class="brand">OR<span>✦</span>BIT</div>
        <div class="tagline">INTELLIGENCE SYSTEM</div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("### Workspace")
    st.markdown("✦ AI Copilot")
    st.markdown("◈ Agent Monitor")
    st.markdown("⌘ MCP Tools")
    st.markdown("◈ Execution Audit")
    st.markdown("◈ Performance Analytics")
    st.markdown("◈ Approval Queue")
    st.markdown("◈ Report Export")

    st.divider()

    st.markdown("### System Status")
    st.success("● All systems operational")

    st.markdown("""
    <div style="font-size:12px;color:#8992a8;line-height:2">
        <b style="color:white">Agent Architecture</b><br>
        ◈ Supervisor Agent<br>
        ◈ Planner Agent<br>
        ◈ Executor Agent<br>
        ◈ Evaluator Agent<br>
        ◈ MCP Tool Server
    </div>
    """, unsafe_allow_html=True)

    st.divider()
    st.markdown("### ◈ Conversation Management")

    if st.button("＋ New Conversation", use_container_width=True):

        new_id = create_new_conversation()

        st.session_state.conversation_id = new_id
        st.session_state.conversation_selector = new_id
        st.session_state.messages = []
        st.session_state.traces = []
        st.session_state.last_orbit_result = None

        st.rerun()

    saved_conversations = list_conversations(limit=50)

    available_conversations = [
        conversation
        for conversation in saved_conversations
        if (
            conversation["message_count"] > 0
            or conversation["conversation_id"]
            == st.session_state.conversation_id
        )
    ]

    conversation_ids = [
        conversation["conversation_id"]
        for conversation in available_conversations
    ]

    conversation_lookup = {
        conversation["conversation_id"]: conversation
        for conversation in available_conversations
    }

    if st.session_state.conversation_id not in conversation_ids:

        fallback_id = recover_active_conversation()

        st.session_state.conversation_id = fallback_id
        st.session_state.conversation_selector = fallback_id

        st.session_state.messages = get_recent_messages(
            fallback_id,
            limit=100
        )

        saved_conversations = list_conversations(limit=50)

        available_conversations = [
            conversation
            for conversation in saved_conversations
            if (
                conversation["message_count"] > 0
                or conversation["conversation_id"] == fallback_id
            )
        ]

        conversation_ids = [
            conversation["conversation_id"]
            for conversation in available_conversations
        ]

        conversation_lookup = {
            conversation["conversation_id"]: conversation
            for conversation in available_conversations
        }

    if conversation_ids:

        if st.session_state.conversation_selector not in conversation_ids:
            st.session_state.conversation_selector = (
                st.session_state.conversation_id
            )

        st.selectbox(
            "Saved Conversations",
            options=conversation_ids,
            format_func=lambda cid: format_conversation(
                cid,
                conversation_lookup
            ),
            key="conversation_selector",
            on_change=load_selected_conversation
        )

    st.caption(
        f"{len(available_conversations)} saved conversations"
    )

    if st.session_state.get("conversation_error"):

        st.warning(
            "A saved conversation could not be loaded. "
            "ORBIT switched to an available conversation."
        )

        del st.session_state["conversation_error"]

    st.divider()
    st.caption("ORBIT AI · VERSION 7.4")


# ==================================================
# HERO SECTION
# ==================================================

st.markdown("""
<div style="
    padding:30px;
    border:1px solid #34304f;
    border-radius:20px;
    background:linear-gradient(120deg,#19172c,#121827,#111c2c);
    margin-bottom:25px;
">
    <div style="
        color:#a995ff;
        font-size:11px;
        letter-spacing:2px;
        font-weight:700;
    ">
        ✦ INTELLIGENT TASK EXECUTION
    </div>
</div>
""", unsafe_allow_html=True)

st.markdown(
    "<h1 style='font-size:32px;color:white;'>"
    "Your AI. Your Workflow. One Copilot."
    "</h1>",
    unsafe_allow_html=True
)

st.markdown("""
<p style="color:#aab2c7;font-size:14px;">
    Coordinate intelligent agents, execute MCP tools
    and automate workflows through natural language.
</p>
""", unsafe_allow_html=True)


# ==================================================
# WORKSPACE ANALYTICS
# ==================================================

st.markdown(
    '<div class="section-title">◈ Workspace Analytics</div>',
    unsafe_allow_html=True
)

analytics = get_analytics()

total = analytics["total"]
completed = analytics["completed"]
pending = analytics["pending"]

completion_rate = (
    (completed / total) * 100
    if total > 0 else 0
)

c1, c2, c3, c4 = st.columns(4)

with c1:
    st.markdown(f"""
    <div class="metric">
        <div class="metric-label">TOTAL TASKS</div>
        <div class="metric-value">{total}</div>
    </div>
    """, unsafe_allow_html=True)

with c2:
    st.markdown(f"""
    <div class="metric">
        <div class="metric-label">COMPLETED</div>
        <div class="metric-value">{completed}</div>
    </div>
    """, unsafe_allow_html=True)

with c3:
    st.markdown(f"""
    <div class="metric">
        <div class="metric-label">PENDING</div>
        <div class="metric-value">{pending}</div>
    </div>
    """, unsafe_allow_html=True)

with c4:
    st.markdown(f"""
    <div class="metric">
        <div class="metric-label">COMPLETION RATE</div>
        <div class="metric-value">{completion_rate:.0f}%</div>
    </div>
    """, unsafe_allow_html=True)

st.progress(completion_rate / 100)


# ==================================================
# TECHNOLOGY STACK
# ==================================================

st.markdown(
    '<div class="section-title">Technology Stack</div>',
    unsafe_allow_html=True
)

tech1, tech2, tech3 = st.columns(3)

with tech1:
    st.markdown("""
    <div class="metric">
        <div class="metric-label">GENERATIVE AI</div>
        <div class="metric-value">Gemini</div>
    </div>
    """, unsafe_allow_html=True)

with tech2:
    st.markdown("""
    <div class="metric">
        <div class="metric-label">AGENT ORCHESTRATION</div>
        <div class="metric-value">LangGraph</div>
    </div>
    """, unsafe_allow_html=True)

with tech3:
    st.markdown("""
    <div class="metric">
        <div class="metric-label">TOOL CONNECTIVITY</div>
        <div class="metric-value">MCP</div>
    </div>
    """, unsafe_allow_html=True)


# ==================================================
# CHAT INTERFACE
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">✦ ORBIT AI Assistant</div>',
    unsafe_allow_html=True
)

st.caption(
    "Create tasks, calculate expressions and manage your workflow."
)

st.markdown("**Try asking ORBIT**")

prompt1, prompt2, prompt3 = st.columns(3)

selected_prompt = None

with prompt1:
    if st.button("＋ Create a task", use_container_width=True):
        selected_prompt = "Create a task called Prepare ORBIT presentation."

with prompt2:
    if st.button("◈ Calculate", use_container_width=True):
        selected_prompt = "Calculate 250 * 4 + 100"

with prompt3:
    if st.button("⌘ List tasks", use_container_width=True):
        selected_prompt = "Show me all my tasks."


# ==================================================
# DISPLAY PERSISTED CHAT HISTORY
# ==================================================

for message in st.session_state.messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])


user_input = st.chat_input("Message ORBIT...")

if selected_prompt:
    user_input = selected_prompt


# ==================================================
# PROCESS USER REQUEST
# ==================================================

if user_input:

    st.session_state.messages.append({
        "role": "user",
        "content": user_input
    })

    save_message(
        st.session_state.conversation_id,
        "user",
        user_input
    )

    with st.chat_message("user"):
        st.markdown(user_input)

    stored_history = get_recent_messages(
        st.session_state.conversation_id,
        limit=11
    )

    conversation_history = stored_history[:-1][-10:]

    with st.chat_message("assistant"):

        with st.spinner(
            "ORBIT agents are analyzing and executing your request..."
        ):

            try:

                result = run_orbit(
                    user_input,
                    conversation_history=conversation_history
                )

                # Persist and verify the workflow immediately.
                save_workflow_result(result)

                response = result.get(
                    "response",
                    "No response generated."
                )

                st.markdown(response)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": response
                })

                save_message(
                    st.session_state.conversation_id,
                    "assistant",
                    response
                )

            except Exception as error:

                error_response = f"Execution failed: {error}"

                st.error(error_response)

                failed_result = {
                    "response": error_response,
                    "workflow_status": "FAILED",
                    "evaluation": "FAILURE",
                    "execution_time": 0,
                    "total_tool_calls": 0,
                    "retry_count": 0,
                    "agent_trace": [
                        f"Application error: {str(error)}"
                    ],
                    "intent": "Application error",
                    "plan": [],
                    "tool_calls": [],
                    "execution_results": []
                }

                save_workflow_result(failed_result)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": error_response
                })

                save_message(
                    st.session_state.conversation_id,
                    "assistant",
                    error_response
                )


# ==================================================
# AGENT MONITOR
# ==================================================

render_agent_monitor()


# ==================================================
# AGENT EXECUTION INTELLIGENCE
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">◈ Agent Execution Intelligence</div>',
    unsafe_allow_html=True
)

latest = get_latest_workflow_result()

if latest:

    st.markdown("### 🧠 Planner Intelligence")

    st.info(
        latest.get("intent", "Intent unavailable")
    )

    st.markdown("### 📋 Execution Plan")

    plan = latest.get("plan", [])

    if plan:

        for index, step in enumerate(plan, 1):
            st.markdown(f"**{index}.** {step}")

    else:
        st.caption("No execution plan generated.")

    left, right = st.columns(2)

    with left:

        st.markdown("### ◈ Agent Execution Trace")

        for step in latest.get("agent_trace", []):

            st.markdown(
                f'<div class="agent-card">● {step}</div>',
                unsafe_allow_html=True
            )

    with right:

        st.markdown("### ⚙️ Selected MCP Tools")

        tool_calls = latest.get("tool_calls", [])

        if tool_calls:

            for tool in tool_calls:

                st.markdown(
                    f"**Tool:** `{tool.get('name', 'Unknown')}`"
                )

                st.json(tool.get("arguments", {}))

        else:
            st.info("No MCP tools selected.")

    st.markdown("### 📡 Actual Tool Results")

    execution_results = latest.get("execution_results", [])

    if execution_results:

        for tool in execution_results:

            if detect_tool_failure(tool):
                st.error(str(tool))
            else:
                st.code(str(tool), language="text")

    else:
        st.info("No tool execution required.")

else:
    st.info("Agent execution details will appear after your first request.")


# ==================================================
# PERSISTENT WORKFLOW HISTORY
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">◈ Persistent Workflow History</div>',
    unsafe_allow_html=True
)

st.caption(
    "Historical agent executions are saved in SQLite "
    "and remain available after application restarts."
)

try:

    current_conversation_id = st.session_state.conversation_id

    workflow_stats = get_workflow_statistics(
        conversation_id=current_conversation_id
    )

    w1, w2, w3, w4 = st.columns(4)

    w1.metric("TOTAL WORKFLOWS", workflow_stats["total"])
    w2.metric("SUCCESSFUL", workflow_stats["successful"])
    w3.metric("FAILED", workflow_stats["failed"])
    w4.metric(
        "AVERAGE TIME",
        f'{workflow_stats["average_time"]:.3f}s'
    )

    workflow_history = get_recent_workflow_results(
        limit=30,
        conversation_id=current_conversation_id
    )

    if workflow_history:

        st.markdown("### Recent Executions")

        for record in workflow_history:

            result = record.get("result", {})

            workflow_status = record.get(
                "workflow_status",
                "UNKNOWN"
            )

            workflow_id = record.get("id", "")
            created_at = record.get("created_at", "Unknown")
            execution_time = record.get("execution_time", 0)

            with st.expander(
                f"Workflow #{workflow_id} · "
                f"{workflow_status} · "
                f"{execution_time:.2f}s"
            ):

                st.caption(f"Saved at: {created_at}")

                st.markdown("**Conversation ID**")
                st.code(
                    record.get("conversation_id") or "Unavailable",
                    language="text"
                )

                st.markdown("**Intent**")
                st.write(
                    result.get("intent", "Not available")
                )

                st.markdown("**Execution Trace**")

                for event in result.get("agent_trace", []):
                    st.write(f"◈ {event}")

                st.markdown("**Execution Plan**")

                for index, step in enumerate(
                    result.get("plan", []),
                    start=1
                ):
                    st.write(f"{index}. {step}")

                st.markdown("**Selected Tools**")
                st.json(result.get("tool_calls", []))

                st.markdown("**Tool Results**")

                st.code(
                    "\n".join(
                        str(item)
                        for item in result.get(
                            "execution_results",
                            []
                        )
                    ) or "No tool results.",
                    language="text"
                )

                st.markdown("**Evaluator Verdict**")
                st.write(
                    result.get("evaluation", "Not available")
                )

    else:

        st.info(
            "No saved workflow executions for this conversation yet."
        )

except Exception as error:

    st.error(
        f"Persistent workflow history unavailable: {error}"
    )


# ==================================================
# INTERACTIVE MCP TOOLS DASHBOARD
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">⌘ MCP Tools Dashboard</div>',
    unsafe_allow_html=True
)

st.caption(
    "Discover, inspect and execute tools through the ORBIT MCP server."
)

try:

    discovered_tools = get_tools()

    status_col, count_col = st.columns(2)

    with status_col:
        st.success("● MCP SERVER CONNECTED")

    with count_col:
        st.metric("DISCOVERED MCP TOOLS", len(discovered_tools))

    if not discovered_tools:

        st.warning("No MCP tools were discovered.")

    else:

        for index, tool in enumerate(discovered_tools):

            tool_name = tool.get("name", f"tool_{index}")
            description = tool.get("description", "No description available.")
            schema = tool.get("input_schema", {})
            properties = schema.get("properties", {})
            required_fields = schema.get("required", [])

            with st.expander(f"⚙️ {tool_name}", expanded=False):

                st.markdown(f"**{tool_name}**")
                st.caption(description)
                st.markdown("#### Tool Input")

                arguments = {}
                form_key = f"mcp_form_{index}_{tool_name}"

                with st.form(key=form_key):

                    for field_name, field_schema in properties.items():

                        field_type = field_schema.get("type", "string")
                        field_description = field_schema.get("description", "")
                        is_required = field_name in required_fields

                        label = (
                            f"{field_name} *"
                            if is_required
                            else field_name
                        )

                        if field_description:
                            st.caption(field_description)

                        if "enum" in field_schema:

                            value = st.selectbox(
                                label,
                                options=field_schema["enum"],
                                key=f"{form_key}_{field_name}"
                            )

                        elif field_type == "boolean":

                            value = st.checkbox(
                                label,
                                key=f"{form_key}_{field_name}"
                            )

                        elif field_type in ("integer", "number"):

                            value = st.text_input(
                                label,
                                placeholder="Enter a number",
                                key=f"{form_key}_{field_name}"
                            )

                        elif field_type in ("object", "array"):

                            value = st.text_area(
                                label,
                                placeholder=(
                                    '{"key": "value"}'
                                    if field_type == "object"
                                    else '["item1", "item2"]'
                                ),
                                key=f"{form_key}_{field_name}"
                            )

                        else:

                            value = st.text_input(
                                label,
                                placeholder=f"Enter {field_name}",
                                key=f"{form_key}_{field_name}"
                            )

                        arguments[field_name] = {
                            "value": value,
                            "type": field_type,
                            "required": is_required
                        }

                    submitted = st.form_submit_button(
                        "▶ Execute MCP Tool",
                        use_container_width=True
                    )

                if submitted:

                    parsed_arguments = {}
                    start_time = time.perf_counter()

                    try:

                        for field_name, field_data in arguments.items():

                            value = field_data["value"]
                            field_type = field_data["type"]
                            is_required = field_data["required"]

                            if field_type == "boolean":

                                parsed_arguments[field_name] = bool(value)

                            elif value == "":

                                if is_required:
                                    raise ValueError(
                                        f"{field_name} is required."
                                    )

                                continue

                            elif field_type == "integer":

                                parsed_arguments[field_name] = int(value)

                            elif field_type == "number":

                                parsed_arguments[field_name] = float(value)

                            elif field_type in ("object", "array"):

                                parsed_value = json.loads(value)

                                if (
                                    field_type == "object"
                                    and not isinstance(parsed_value, dict)
                                ):
                                    raise ValueError(
                                        f"{field_name} must be a JSON object."
                                    )

                                if (
                                    field_type == "array"
                                    and not isinstance(parsed_value, list)
                                ):
                                    raise ValueError(
                                        f"{field_name} must be a JSON array."
                                    )

                                parsed_arguments[field_name] = parsed_value

                            else:

                                parsed_arguments[field_name] = value

                        if tool_name in SENSITIVE_TOOLS:

                            approval_id = create_approval(
                                tool_name,
                                parsed_arguments
                            )

                            st.session_state.mcp_tool_outputs[tool_name] = {
                                "status": "PENDING",
                                "arguments": parsed_arguments,
                                "output": (
                                    f"Approval request #{approval_id} "
                                    "submitted. Waiting for human approval."
                                ),
                                "execution_time": 0
                            }

                            st.info(
                                f"Approval required. Request ID: #{approval_id}"
                            )

                        else:

                            output = run_tool(
                                tool_name,
                                parsed_arguments
                            )

                            execution_time = (
                                time.perf_counter() - start_time
                            )

                            status = (
                                "FAILED"
                                if detect_tool_failure(output)
                                else "SUCCESS"
                            )

                            log_manual_execution(
                                tool_name,
                                parsed_arguments,
                                output,
                                execution_time,
                                status
                            )

                            st.session_state.mcp_tool_outputs[tool_name] = {
                                "status": status,
                                "arguments": parsed_arguments,
                                "output": str(output),
                                "execution_time": execution_time
                            }

                    except Exception as error:

                        execution_time = (
                            time.perf_counter() - start_time
                        )

                        error_message = str(error)

                        try:

                            log_manual_execution(
                                tool_name,
                                parsed_arguments,
                                error_message,
                                execution_time,
                                "FAILED"
                            )

                        except Exception as audit_error:

                            st.warning(
                                f"Audit logging failed: {audit_error}"
                            )

                        st.session_state.mcp_tool_outputs[tool_name] = {
                            "status": "FAILED",
                            "arguments": parsed_arguments,
                            "output": error_message,
                            "execution_time": execution_time
                        }

                if tool_name in st.session_state.mcp_tool_outputs:

                    tool_result = st.session_state.mcp_tool_outputs[tool_name]

                    st.markdown("#### Execution Result")

                    if tool_result["status"] == "SUCCESS":
                        st.success("● EXECUTION SUCCESSFUL")

                    elif tool_result["status"] == "PENDING":
                        st.warning("● WAITING FOR APPROVAL")

                    else:
                        st.error("● EXECUTION FAILED")

                    st.markdown("**Submitted Arguments**")
                    st.json(tool_result["arguments"])

                    st.markdown("**Tool Output**")
                    st.code(tool_result["output"], language="text")

                    st.caption(
                        "Execution time: "
                        f"{tool_result.get('execution_time', 0):.3f}s"
                    )

                st.caption("MCP TOOL · AVAILABLE")

except Exception as error:

    st.error(f"MCP dashboard unavailable: {error}")


# ==================================================
# HUMAN-IN-THE-LOOP APPROVAL QUEUE
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">◈ Human-in-the-Loop Approval</div>',
    unsafe_allow_html=True
)

st.caption(
    "Review and authorize sensitive MCP tool executions."
)

try:

    pending_approvals = get_pending_approvals()

    st.metric("PENDING APPROVAL REQUESTS", len(pending_approvals))

    if not pending_approvals:
        st.success("All approval requests have been processed.")

    for approval in pending_approvals:

        approval_id = approval["id"]
        tool_name = approval["tool_name"]
        arguments = json.loads(approval["arguments"])

        with st.container(border=True):

            st.markdown(f"### Approval Request #{approval_id}")
            st.write(f"**Tool:** {tool_name}")
            st.write("**Requested Arguments:**")
            st.json(arguments)

            col1, col2 = st.columns(2)

            with col1:

                if st.button(
                    "✓ Approve & Execute",
                    key=f"approve_{approval_id}",
                    use_container_width=True
                ):

                    execution_start = time.perf_counter()

                    try:

                        output = run_tool(tool_name, arguments)

                        execution_time = (
                            time.perf_counter() - execution_start
                        )

                        status = (
                            "FAILED"
                            if detect_tool_failure(output)
                            else "SUCCESS"
                        )

                        log_manual_execution(
                            tool_name,
                            arguments,
                            output,
                            execution_time,
                            status
                        )

                        update_approval(
                            approval_id,
                            "EXECUTED" if status == "SUCCESS" else "FAILED",
                            str(output)
                        )

                        st.session_state.mcp_tool_outputs[tool_name] = {
                            "status": status,
                            "arguments": arguments,
                            "output": str(output),
                            "execution_time": execution_time
                        }

                        if status == "SUCCESS":
                            st.success("Approved and executed successfully.")
                        else:
                            st.error(f"Execution failed: {output}")

                        st.rerun()

                    except Exception as error:

                        execution_time = (
                            time.perf_counter() - execution_start
                        )

                        try:

                            log_manual_execution(
                                tool_name,
                                arguments,
                                str(error),
                                execution_time,
                                "FAILED"
                            )

                        except Exception:
                            pass

                        update_approval(
                            approval_id,
                            "FAILED",
                            str(error)
                        )

                        st.error(f"Execution failed: {error}")

            with col2:

                if st.button(
                    "✕ Reject",
                    key=f"reject_{approval_id}",
                    use_container_width=True
                ):

                    update_approval(
                        approval_id,
                        "REJECTED",
                        "Rejected by user."
                    )

                    st.warning("Approval request rejected.")
                    st.rerun()

    with st.expander("Approval History"):

        history = get_approval_history(limit=20)

        if history:

            for item in history:

                st.write(
                    f"**#{item['id']}** · "
                    f"{item['tool_name']} · "
                    f"{item['status']}"
                )

                st.caption(f"Created: {item['created_at']}")

                if item.get("output"):
                    st.caption(f"Result: {item['output']}")

        else:
            st.info("No approval history available.")

except Exception as error:

    st.error(f"Approval system unavailable: {error}")


# ==================================================
# REPORT EXPORT CENTER
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">◈ Report Export Center</div>',
    unsafe_allow_html=True
)

st.caption(
    "Export execution audit records and human approval history."
)

try:

    audit_export = get_recent_audit_logs(limit=1000)
    approval_export = get_approval_history(limit=1000)

    export_col1, export_col2 = st.columns(2)

    with export_col1:

        st.markdown("### Execution Audit Report")

        if audit_export:

            audit_df = pd.DataFrame(audit_export)

            st.download_button(
                label="⬇ Download Execution Audit CSV",
                data=audit_df.to_csv(index=False).encode("utf-8"),
                file_name="orbit_execution_audit.csv",
                mime="text/csv",
                use_container_width=True
            )

            st.caption(
                f"{len(audit_df)} execution records available."
            )

        else:
            st.info("No execution records available for export.")

    with export_col2:

        st.markdown("### Approval History Report")

        if approval_export:

            approval_df = pd.DataFrame(approval_export)

            st.download_button(
                label="⬇ Download Approval History CSV",
                data=approval_df.to_csv(index=False).encode("utf-8"),
                file_name="orbit_approval_history.csv",
                mime="text/csv",
                use_container_width=True
            )

            st.caption(
                f"{len(approval_df)} approval records available."
            )

        else:
            st.info("No approval records available for export.")

except Exception as error:

    st.error(f"Report export unavailable: {error}")


# ==================================================
# UNIFIED EXECUTION AUDIT
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">◈ Unified Execution Audit</div>',
    unsafe_allow_html=True
)

st.caption(
    "Persistent records of autonomous agent and manual MCP tool executions."
)

try:

    audit_stats = get_audit_statistics()

    audit_col1, audit_col2, audit_col3 = st.columns(3)

    audit_col1.metric("TOTAL EXECUTIONS", audit_stats["total"])
    audit_col2.metric("SUCCESSFUL", audit_stats["successful"])
    audit_col3.metric("FAILED", audit_stats["failed"])

    audit_logs = get_recent_audit_logs(limit=50)

    if audit_logs:

        st.markdown("### Recent Execution History")

        agent_count = sum(
            1 for log in audit_logs
            if log.get("source") == "agent"
        )

        manual_count = sum(
            1 for log in audit_logs
            if log.get("source", "manual") == "manual"
        )

        source_col1, source_col2 = st.columns(2)

        source_col1.metric("AUTONOMOUS TOOL CALLS", agent_count)
        source_col2.metric("MANUAL TOOL CALLS", manual_count)

        for log in audit_logs:

            tool_name = log.get("tool_name", "Unknown")
            status = log.get("status", "UNKNOWN")
            source = log.get("source", "manual")
            record_id = log.get("id", "")

            with st.expander(
                f"#{record_id} · {tool_name} · {status} · {source.upper()}"
            ):

                info_col1, info_col2 = st.columns(2)

                with info_col1:

                    st.markdown("**Tool Name**")
                    st.write(tool_name)

                    st.markdown("**Execution Source**")
                    st.write(source.upper())

                with info_col2:

                    st.markdown("**Execution Status**")

                    if status == "SUCCESS":
                        st.success(status)
                    else:
                        st.error(status)

                    st.markdown("**Execution Duration**")
                    st.write(
                        f"{log.get('execution_time', 0):.3f} seconds"
                    )

                st.markdown("**Timestamp (UTC)**")
                st.caption(log.get("timestamp", "Unavailable"))

                st.markdown("**Arguments**")

                try:

                    st.json(
                        json.loads(log.get("arguments") or "{}")
                    )

                except (json.JSONDecodeError, TypeError):

                    st.code(
                        str(log.get("arguments")),
                        language="text"
                    )

                st.markdown("**Execution Output**")

                st.code(
                    str(log.get("output", "")),
                    language="text"
                )

    else:

        st.info(
            "No execution records available. "
            "Run an agent workflow or execute an MCP tool "
            "to create audit records."
        )

except Exception as error:

    st.error(f"Unable to load execution audit: {error}")


# ==================================================
# AGENT PERFORMANCE ANALYTICS
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">◈ Agent Performance Analytics</div>',
    unsafe_allow_html=True
)

st.caption(
    "Measure execution reliability, tool utilization and agent performance."
)

try:

    performance = get_performance_data(limit=1000)

    p1, p2, p3, p4 = st.columns(4)

    p1.metric("TOTAL EXECUTIONS", performance["total"])

    p2.metric(
        "SUCCESS RATE",
        f'{performance["success_rate"]:.1f}%'
    )

    p3.metric(
        "FAILED EXECUTIONS",
        performance["failed"]
    )

    p4.metric(
        "AVERAGE EXECUTION TIME",
        f'{performance["average_time"]:.3f}s'
    )

    st.markdown("### Execution Sources")

    source1, source2 = st.columns(2)

    source1.metric(
        "AGENT EXECUTIONS",
        performance["agent_executions"]
    )

    source2.metric(
        "MANUAL EXECUTIONS",
        performance["manual_executions"]
    )

    st.markdown("### Tool Performance")

    tool_data = performance["tool_performance"]

    if tool_data:

        tool_df = pd.DataFrame(tool_data)

        st.bar_chart(
            tool_df.set_index("tool")["executions"]
        )

        st.dataframe(
            tool_df,
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("No tool performance data available yet.")

    st.markdown("### Last 7 Days Execution Trend")

    trend_data = performance["execution_trend"]

    if trend_data:

        trend_df = pd.DataFrame(trend_data)

        st.line_chart(
            trend_df.set_index("date")["executions"]
        )

    else:
        st.info("Execution trend data is not available yet.")

except Exception as error:

    st.error(f"Performance analytics unavailable: {error}")


# ==================================================
# TASK MANAGEMENT
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">◈ Task Management</div>',
    unsafe_allow_html=True
)

if st.button("↻ Refresh Dashboard"):
    st.rerun()

try:

    task_data = run_tool("list_tasks", {})

    if task_data == "No tasks found.":

        st.info("No tasks available.")

    else:

        for line in str(task_data).splitlines():

            st.markdown(
                f'<div class="task-card">{line}</div>',
                unsafe_allow_html=True
            )

except Exception as error:

    st.warning(f"Unable to load tasks: {error}")


# ==================================================
# PERSISTENT CONVERSATION MEMORY MONITOR
# ==================================================

st.markdown("---")

st.markdown(
    '<div class="section-title">◈ Persistent Conversation Memory</div>',
    unsafe_allow_html=True
)

st.caption(
    "Conversation history is stored in SQLite and restored when ORBIT restarts."
)

persisted_messages = get_recent_messages(
    st.session_state.conversation_id,
    limit=100
)

memory_col1, memory_col2, memory_col3 = st.columns(3)

memory_col1.metric(
    "PERSISTED MESSAGES",
    len(persisted_messages)
)

memory_col2.metric(
    "PLANNER CONTEXT",
    min(max(len(persisted_messages) - 1, 0), 10)
)

memory_col3.metric("MEMORY STATUS", "ACTIVE")

st.markdown("**Active Conversation ID**")

st.code(
    st.session_state.conversation_id,
    language="text"
)

with st.expander("View Recent Persistent Conversation Context"):

    if persisted_messages:

        for message in persisted_messages[-10:]:

            st.markdown(
                f"**{message['role'].upper()}:** "
                f"{message['content']}"
            )

    else:
        st.info("No conversation history available yet.")


# ==================================================
# FOOTER
# ==================================================

st.markdown("""
<div class="footer">
    ORBIT AI COPILOT · POWERED BY GEMINI · LANGGRAPH · MCP
    <br>
    INTELLIGENT MULTI-AGENT AUTOMATION
    <br>
    VERSION 7.4 · HUMAN APPROVAL · REPORT EXPORT
    · PERFORMANCE ANALYTICS · UNIFIED AUDIT
    · INTERACTIVE MCP · PERSISTENT MEMORY
    · PERSISTENT WORKFLOW HISTORY
</div>
""", unsafe_allow_html=True)
