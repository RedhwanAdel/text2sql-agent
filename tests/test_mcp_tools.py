import asyncio
import json

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from text2sql.mcp_server import server


def _text(result):
    return "".join(block.text for block in result.content if hasattr(block, "text"))


def test_all_tools_are_registered_with_valid_schemas_and_annotations():
    async def inspect_tools():
        async with create_connected_server_and_client_session(server.mcp) as session:
            response = await session.list_tools()
            return {tool.name: tool for tool in response.tools}

    tools = asyncio.run(inspect_tools())
    assert set(tools) == {"list_tables", "search_schema", "get_table_schema", "execute_sql"}

    expected_annotations = {
        "list_tables": (False, False, True, True),
        "search_schema": (False, False, True, True),
        "get_table_schema": (False, False, True, True),
        "execute_sql": (True, False, True, True),
    }
    for name, tool in tools.items():
        assert tool.inputSchema["type"] == "object"
        assert isinstance(tool.inputSchema.get("properties"), dict)
        annotations = tool.annotations
        assert annotations is not None
        actual = (
            annotations.readOnlyHint,
            annotations.destructiveHint,
            annotations.idempotentHint,
            annotations.openWorldHint,
        )
        assert actual == expected_annotations[name]

    assert "query" in tools["search_schema"].inputSchema["properties"]
    assert "table_name" in tools["get_table_schema"].inputSchema["properties"]
    assert "query" in tools["execute_sql"].inputSchema["properties"]


@pytest.mark.parametrize(
    ("tool_name", "arguments", "patch_name", "return_value", "expected"),
    [
        ("list_tables", {}, "list_all_tables", ["dbo.Customer", "dbo.Order"], "dbo.Customer\ndbo.Order"),
        ("search_schema", {"query": "orders", "k": 2}, "_search_schema", "Table: dbo.Order", "Table: dbo.Order"),
        ("get_table_schema", {"table_name": "dbo.Order"}, "_get_table_schema", "Table: dbo.Order", "Table: dbo.Order"),
    ],
)
def test_schema_tools_call_expected_backend(tool_name, arguments, patch_name, return_value, expected, monkeypatch):
    monkeypatch.setattr(server, patch_name, lambda *args, **kwargs: return_value)

    async def call_tool():
        async with create_connected_server_and_client_session(server.mcp) as session:
            return await session.call_tool(tool_name, arguments)

    assert _text(asyncio.run(call_tool())) == expected


def test_execute_sql_returns_json_for_valid_select(monkeypatch):
    monkeypatch.setattr(server, "run_query", lambda query: (["value"], [{"value": 7}]))

    async def call_tool():
        async with create_connected_server_and_client_session(server.mcp) as session:
            return await session.call_tool("execute_sql", {"query": "SELECT 7 AS value"})

    assert json.loads(_text(asyncio.run(call_tool()))) == {
        "columns": ["value"],
        "rows": [{"value": 7}],
    }


def test_execute_sql_validation_and_database_errors_hide_internals(monkeypatch):
    def reject(_query):
        raise ValueError("مسموح فقط باستعلامات SELECT / CTE للقراءة فقط.")

    monkeypatch.setattr(server, "run_query", reject)

    async def call_tool(query="DELETE FROM t"):
        async with create_connected_server_and_client_session(server.mcp) as session:
            return await session.call_tool("execute_sql", {"query": query})

    assert "SELECT" in _text(asyncio.run(call_tool()))

    for error in (
        RuntimeError("PWD=secret; host detail"),
        ValueError("connection URL contains secret; host detail"),
    ):
        def database_failure(_query, error=error):
            raise error

        monkeypatch.setattr(server, "run_query", database_failure)
        response = _text(asyncio.run(call_tool("SELECT 1")))
        assert "secret" not in response
        assert "host detail" not in response
        assert "تعذّر تنفيذ الاستعلام" in response
