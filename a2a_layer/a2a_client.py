
import asyncio
import json
import httpx

from a2a.client import A2ACardResolver, create_client, ClientConfig
from a2a.helpers import new_text_message
from a2a.types import Role, SendMessageRequest


A2A_SERVER_URL = "http://127.0.0.1:9999"


async def delegate_to_executor(tool_calls):

    async with httpx.AsyncClient() as http_client:

        # Discover the ORBIT Executor Agent
        resolver = A2ACardResolver(
            httpx_client=http_client,
            base_url=A2A_SERVER_URL
        )

        agent_card = await resolver.get_agent_card()

        print("\nAgent discovered:", agent_card.name)

        # Create A2A client
        client = await create_client(
            agent=agent_card,
            client_config=ClientConfig(streaming=False)
        )

        try:
            # Prepare task message
            message = new_text_message(
                json.dumps(tool_calls),
                role=Role.ROLE_USER
            )

            request = SendMessageRequest(message=message)

            print("\nSending task through A2A...")

            # Send task to Executor Agent
            async for response in client.send_message(request):
                print("\nA2A Response:")
                print(response)
                return response

        finally:
            await client.close()


async def main():

    print("ORBIT A2A Client Started")

    # Sample MCP tool call
    sample_tool_calls = [
        {
            "name": "calculate",
            "arguments": {
                "expression": "2 + 3"
            }
        }
    ]

    await delegate_to_executor(sample_tool_calls)


if __name__ == "__main__":
    asyncio.run(main())
def delegate_to_executor_sync(tool_calls):
    """
    Synchronous bridge for the LangGraph workflow.
    Sends planned tool calls through the A2A client
    and extracts the MCP execution results.
    """

    response = asyncio.run(
        delegate_to_executor(tool_calls)
    )

    # Handle an SDK response wrapped in a RootModel.
    task = getattr(response, "root", response)

    status = getattr(task, "status", None)
    state = getattr(status, "state", None)

    if state is not None and "COMPLETED" not in str(state):
        raise RuntimeError(
            f"A2A Executor did not complete the task. Status: {state}"
        )

    artifacts = getattr(task, "artifacts", None) or []

    for artifact in artifacts:
        for part in artifact.parts:
            output_text = getattr(part, "text", None)

            if output_text:
                results = json.loads(output_text)

                if not isinstance(results, list):
                    raise RuntimeError(
                        "A2A Executor returned an invalid result format."
                    )

                return results

    raise RuntimeError(
        "A2A Executor completed without returning an artifact."
    )
