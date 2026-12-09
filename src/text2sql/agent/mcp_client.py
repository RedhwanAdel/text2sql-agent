import sys

from langchain_mcp_adapters.client import MultiServerMCPClient


async def get_mcp_tools() -> dict:
    client = MultiServerMCPClient(
        {
            "db_tools": {
                "command": sys.executable,
                "args": ["-m", "text2sql.mcp_server.server"],
                "transport": "stdio",
            }
        }
    )
    tools = await client.get_tools()
    return {t.name: t for t in tools}
