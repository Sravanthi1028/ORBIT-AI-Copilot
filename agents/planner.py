
import json
import os

from dotenv import load_dotenv
from google import genai


# ==================================================
# CONFIGURATION
# ==================================================

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY is missing from your .env file.")

client = genai.Client(api_key=API_KEY)

MAX_TOOL_CALLS = 5
MAX_HISTORY_MESSAGES = 10


# ==================================================
# JSON RESPONSE PARSER
# ==================================================

def parse_json_response(response_text):

    if not response_text:
        raise ValueError("Planner returned an empty response.")

    text = response_text.strip()

    if text.startswith("```"):
        lines = text.splitlines()

        if lines and lines[0].startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        text = "\n".join(lines).strip()

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:
        raise ValueError("Planner did not return valid JSON.")

    result = json.loads(text[start:end + 1])

    if not isinstance(result, dict):
        raise ValueError("Planner JSON must be an object.")

    return result


# ==================================================
# MCP TOOL VALIDATION
# ==================================================

def validate_tool_call(tool_call, available_tools):

    tool_name = tool_call.get("name")
    arguments = tool_call.get("arguments", {})

    if not isinstance(tool_name, str) or not tool_name:
        return False, "Tool name is missing or invalid."

    if not isinstance(arguments, dict):
        return False, "Tool arguments must be a JSON object."

    tool_definition = next(
        (
            tool for tool in available_tools
            if tool.get("name") == tool_name
        ),
        None
    )

    if not tool_definition:
        return False, f"Unknown MCP tool: {tool_name}"

    schema = tool_definition.get("input_schema", {})
    properties = schema.get("properties", {})
    required = schema.get("required", [])

    if not isinstance(properties, dict):
        return False, f"Invalid schema for tool: {tool_name}"

    for required_argument in required:
        if required_argument not in arguments:
            return False, (
                f"Missing required argument: {required_argument}"
            )

    for argument_name in arguments:
        if argument_name not in properties:
            return False, (
                f"Unsupported argument: {argument_name}"
            )

    type_mapping = {
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "object": dict,
        "array": list
    }

    for argument_name, argument_value in arguments.items():

        expected_type = properties[argument_name].get("type")
        python_type = type_mapping.get(expected_type)

        if not python_type:
            continue

        if expected_type in ("integer", "number"):
            if isinstance(argument_value, bool):
                return False, (
                    f"{argument_name} must be a {expected_type}."
                )

        if not isinstance(argument_value, python_type):
            return False, (
                f"Invalid type for {argument_name}. "
                f"Expected {expected_type}."
            )

    return True, None


# ==================================================
# INTELLIGENT PLAN GENERATION
# ==================================================

def create_plan(
    user_input,
    available_tools,
    conversation_history=None
):

    conversation_history = conversation_history or []

    recent_history = conversation_history[
        -MAX_HISTORY_MESSAGES:
    ]

    # --------------------------------------------------
    # BUILD PLANNER PROMPT
    # --------------------------------------------------

    prompt = f"""
You are ORBIT's Advanced Planner Agent.

You are responsible for understanding user requests,
decomposing complex tasks and selecting MCP tools.

YOUR RESPONSIBILITIES:

1. Understand the user's actual intent.
2. Break complex requests into logical execution steps.
3. Identify which steps require MCP tools.
4. Select the correct tools from the available tools.
5. Generate arguments matching the tool schemas.
6. Use conversation history to resolve references.
7. Avoid unnecessary tool calls.
8. Never pretend that a tool was executed.

RECENT CONVERSATION HISTORY:

{json.dumps(recent_history, ensure_ascii=False, indent=2)}

AVAILABLE MCP TOOLS:

{json.dumps(available_tools, ensure_ascii=False, indent=2)}

CURRENT USER REQUEST:

{user_input}


IMPORTANT TOOL SELECTION RULES:

A. TASK DATABASE LOOKUPS

The task database is the source of truth for saved tasks.

Use list_tasks when the user asks questions such as:

- What tasks have I created?
- What was the task I created earlier?
- Show my previous tasks.
- Which tasks are pending?
- Which tasks have I completed?
- Did I create a particular task?
- Show my saved tasks.

If the requested task information is not explicitly available
in reliable conversation history, call list_tasks.

Do not guess database contents from conversation context.

B. TASK CREATION

Use create_task when the user explicitly asks to create,
add, save or remember a task in the task manager.

Follow the tool schema exactly.

C. TASK COMPLETION

Use complete_task when the required task ID is available
from reliable conversation history or previous tool results.

Never invent a task ID.

If the task cannot be identified reliably, request clarification
instead of completing an arbitrary task.

D. TASK ANALYTICS

Use get_task_analytics when the user asks for:

- Total task count.
- Completed task count.
- Pending task count.
- Task completion percentage.
- Overall task statistics.

E. CALCULATIONS

Use calculate when an actual mathematical calculation
is requested.

Do not use it for ordinary conceptual questions.

F. ORDINARY QUESTIONS

For general explanations, interview questions, coding
concepts and normal conversation, do not call MCP tools
unless a tool is genuinely required.

G. COMPLEX REQUESTS

Break complex requests into ordered steps.

Select only tools that are actually available.

Do not invent tool names or arguments.

Do not create dependent tool calls if their required
arguments are not yet available.

Never repeat an operation that already succeeded unless
the user explicitly requests it.

Select no more than {MAX_TOOL_CALLS} tool calls.

If clarification is required, return an empty tool_calls list
and explain what information is missing in the plan.

You are generating a plan only. Do not claim execution.


RETURN ONLY VALID JSON:

{{
    "intent": "Description of the user's intent",
    "plan": [
        "Understand the request",
        "Select the appropriate operation"
    ],
    "tool_calls": [
        {{
            "name": "list_tasks",
            "arguments": {{}}
        }}
    ]
}}

Return JSON only. No Markdown or additional text.
"""

    # --------------------------------------------------
    # GENERATE PLAN USING GEMINI
    # --------------------------------------------------

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt
    )

    planner_result = parse_json_response(response.text)

    # --------------------------------------------------
    # VALIDATE PLANNER OUTPUT STRUCTURE
    # --------------------------------------------------

    intent = planner_result.get(
        "intent",
        "Understand user request"
    )

    plan = planner_result.get("plan", [])
    tool_calls = planner_result.get("tool_calls", [])

    if not isinstance(plan, list):
        raise ValueError("Planner plan must be a JSON array.")

    if not isinstance(tool_calls, list):
        raise ValueError("Planner tool_calls must be a JSON array.")

    # --------------------------------------------------
    # VALIDATE TOOL CALLS AGAINST MCP SCHEMAS
    # --------------------------------------------------

    validated_tool_calls = []
    validation_messages = []
    seen_calls = set()

    for tool_call in tool_calls[:MAX_TOOL_CALLS]:

        if not isinstance(tool_call, dict):
            validation_messages.append(
                "Planner generated an invalid tool call."
            )
            continue

        is_valid, error_message = validate_tool_call(
            tool_call,
            available_tools
        )

        if not is_valid:
            validation_messages.append(error_message)
            continue

        signature = json.dumps(
            tool_call,
            sort_keys=True
        )

        if signature in seen_calls:
            continue

        seen_calls.add(signature)

        validated_tool_calls.append({
            "name": tool_call["name"],
            "arguments": tool_call.get("arguments", {})
        })

    # --------------------------------------------------
    # HANDLE INVALID TOOL CALLS
    # --------------------------------------------------

    if validation_messages:

        for message in validation_messages:
            plan.append(
                f"Tool validation failed: {message}"
            )

        # Do not silently treat an invalid tool plan
        # as a successful no-tool workflow.
        if not validated_tool_calls and tool_calls:
            raise ValueError(
                "Planner generated invalid MCP tool calls: "
                + "; ".join(validation_messages)
            )

    # --------------------------------------------------
    # FINAL EXECUTION PLAN
    # --------------------------------------------------

    if not validated_tool_calls and tool_calls:
        raise ValueError(
            "No valid MCP tool calls remain after validation."
        )

    return {
        "intent": str(intent),
        "plan": [str(step) for step in plan],
        "tool_calls": validated_tool_calls
    }
