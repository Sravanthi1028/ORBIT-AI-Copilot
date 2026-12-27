
import os

from dotenv import load_dotenv
from google import genai


load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
)

client = genai.Client(api_key=API_KEY) if API_KEY else None


FAILURE_INDICATORS = [
    "failed:",
    "error:",
    "execution failed:",
    "planning failed:",
    "not found",
    "no task found",
    "invalid",
    "permission denied",
    "timeout",
    "exception"
]


def detect_failure(results):

    for result in results:

        text = str(result).lower()

        if any(
            indicator in text
            for indicator in FAILURE_INDICATORS
        ):
            return True

    return False


def evaluate_execution(
    user_input,
    tool_calls,
    execution_results
):

    if not tool_calls:
        return "SUCCESS"

    if not execution_results:
        return "FAILURE"

    if len(execution_results) < len(tool_calls):
        return "FAILURE"

    if detect_failure(execution_results):
        return "FAILURE"

    # Deterministic fallback if Gemini is unavailable.
    if client is None:
        return "SUCCESS"

    prompt = f"""
You are ORBIT's Evaluator Agent.

Evaluate the actual execution results.

USER REQUEST:
{user_input}

PLANNED TOOLS:
{tool_calls}

EXECUTION RESULTS:
{execution_results}

Determine whether the requested operation was completed.

Return exactly one word:
SUCCESS
or
FAILURE
"""

    try:

        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )

        verdict = (response.text or "").strip().upper()

        if verdict == "SUCCESS":
            return "SUCCESS"

        return "FAILURE"

    except Exception:
        # Execution passed deterministic checks.
        # Do not make workflow success depend on
        # a second Gemini API request.
        return "SUCCESS"
