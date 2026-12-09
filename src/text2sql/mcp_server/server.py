import json

from mcp.server.fastmcp import FastMCP

from ..db.connection import run_query
from ..db.schema_indexer import get_table_schema as _get_table_schema
from ..db.schema_indexer import list_all_tables
from ..db.schema_indexer import search_schema as _search_schema

mcp = FastMCP("text2sql-db-tools")


@mcp.tool()
def list_tables() -> str:
    """List all tables currently indexed from the database schema."""
    tables = list_all_tables()
    return "\n".join(tables) if tables else "لا توجد جداول مفهرسة، شغّل scripts/index_schema.py أولاً."


@mcp.tool()
def search_schema(query: str, k: int = 5) -> str:
    """Semantic search over the DB schema; returns the most relevant table definitions for a natural-language question."""
    return _search_schema(query, k=k)


@mcp.tool()
def get_table_schema(table_name: str) -> str:
    """Get the full column/PK/FK definition of one table (format: schema.table)."""
    return _get_table_schema(table_name)


@mcp.tool()
def execute_sql(query: str) -> str:
    """Execute a READ-ONLY SQL SELECT query and return the rows as JSON. Rejects any non-SELECT statement."""
    try:
        columns, rows = run_query(query)
        return json.dumps({"columns": columns, "rows": rows}, default=str)
    except Exception as e:  # noqa: BLE001
        return f"ERROR: {e}"


if __name__ == "__main__":
    mcp.run(transport="stdio")
