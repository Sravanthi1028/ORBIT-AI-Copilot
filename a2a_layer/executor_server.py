
import asyncio
import json
import uvicorn

from starlette.applications import Starlette

from a2a.helpers import (
    get_message_text,
    new_task_from_user_message,
    new_text_message,
    new_text_part,
)

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater

from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    TaskState,
)

from agents.executor import execute_plan


class OrbitExecutorAgent(AgentExecutor):

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ):

        if context.current_task:
            task = context.current_task
        else:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(
            event_queue=event_queue,
            task_id=task.id,
            context_id=task.context_id,
        )

        await updater.update_status(
            state=TaskState.TASK_STATE_WORKING,
            message=new_text_message(
                "ORBIT Executor is processing the task"
            ),
        )

        try:
            request_text = get_message_text(context.message)

            tool_calls = json.loads(request_text)

            if not isinstance(tool_calls, list):
                raise ValueError(
                    "Expected a list of MCP tool calls"
                )

            # Run synchronous MCP execution outside
            # the A2A asynchronous event loop.
            results = await asyncio.to_thread(
                execute_plan,
                tool_calls
            )

            output = json.dumps(
                results,
                indent=2,
                default=str
            )

            await updater.add_artifact(
                parts=[
                    new_text_part(
                        text=output,
                        media_type="text/plain",
                    )
                ]
            )

            await updater.update_status(
                state=TaskState.TASK_STATE_COMPLETED,
                message=new_text_message(
                    "ORBIT execution completed"
                ),
            )

        except Exception as error:

            await updater.update_status(
                state=TaskState.TASK_STATE_FAILED,
                message=new_text_message(
                    f"Execution failed: {str(error)}"
                ),
            )

    async def cancel(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ):
        raise NotImplementedError(
            "Cancellation is not supported"
        )


capabilities = AgentCapabilities(
    streaming=False
)

executor_skill = AgentSkill(
    id="orbit_executor",
    name="ORBIT Executor",
    description="Executes delegated MCP tool calls",
    tags=["execution", "MCP", "automation"],
    examples=[
        "Execute approved MCP tool calls",
        "Calculate a mathematical expression",
        "Create or complete a task",
    ],
    input_modes=["text/plain"],
    output_modes=["text/plain"],
)

agent_card = AgentCard(
    name="ORBIT Executor Agent",
    description="A2A-enabled agent that executes ORBIT MCP tools",
    version="1.0.0",
    default_input_modes=["text/plain"],
    default_output_modes=["text/plain"],
    capabilities=capabilities,
    supported_interfaces=[
        AgentInterface(
            url="http://127.0.0.1:9999",
            protocol_binding="JSONRPC",
            protocol_version="1.0",
        )
    ],
    skills=[executor_skill],
)

request_handler = DefaultRequestHandler(
    agent_executor=OrbitExecutorAgent(),
    task_store=InMemoryTaskStore(),
    agent_card=agent_card,
)

routes = []
routes.extend(create_agent_card_routes(agent_card))
routes.extend(create_jsonrpc_routes(request_handler, "/"))

app = Starlette(routes=routes)


if __name__ == "__main__":

    print("ORBIT A2A Executor Agent starting...")
    print(
        "Agent Card: "
        "http://127.0.0.1:9999/.well-known/agent-card.json"
    )

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=9999
    )
