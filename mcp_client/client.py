

import sys
import asyncio
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# ==================================================
# MCP SERVER CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

SERVER_PATH = (
    PROJECT_ROOT / "mcp_servers" / "tools_server.py"
)


# ==================================================
# DISCOVER MCP TOOLS
# ==================================================

async def discover_tools():
    """Connect to MCP server and discover available tools."""

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)],
        env=None
    )

    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            await session.initialize()

            result = await session.list_tools()

            return [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.inputSchema
                }
                for tool in result.tools
            ]


# ==================================================
# EXECUTE MCP TOOL
# ==================================================

async def execute_tool(tool_name: str, arguments: dict):
    """Execute a tool registered with the MCP server."""

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)],
        env=None
    )

    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            await session.initialize()

            available_tools = await session.list_tools()

            allowed_names = {
                tool.name
                for tool in available_tools.tools
            }

            if tool_name not in allowed_names:

                raise ValueError(
                    f"Unknown MCP tool: {tool_name}"
                )

            result = await session.call_tool(
                tool_name,
                arguments=arguments
            )

            if result.isError:
                raise RuntimeError(
                    "\n".join(
                        item.text
                        for item in result.content
                        if hasattr(item, "text")
                    )
                )

            return "\n".join(
                item.text
                for item in result.content
                if hasattr(item, "text")
            )


# ==================================================
# PUBLIC MCP CLIENT FUNCTIONS
# ==================================================

def get_tools():
    """Return dynamically discovered MCP tools."""

    return asyncio.run(discover_tools())


def run_tool(tool_name: str, arguments: dict):
    """Run an MCP tool."""

    return asyncio.run(
        execute_tool(tool_name, arguments)
    )


# ==================================================
# DIRECT TEST
# ==================================================

if __name__ == "__main__":

    print("ORBIT MCP CLIENT")

    print("\nDiscovering MCP tools...\n")

    for tool in get_tools():

        print(f"Tool: {tool['name']}")

        print(
            f"Description: {tool['description']}"
        )

        print(
            f"Input Schema: {tool['input_schema']}"
        )

        print("-" * 50)
