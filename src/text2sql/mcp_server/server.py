import json

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from ..db.connection import is_safe_select, run_query
from ..db.schema_indexer import get_table_schema as _get_table_schema
from ..db.schema_indexer import list_all_tables
from ..db.schema_indexer import search_schema as _search_schema

mcp = FastMCP("text2sql-db-tools")

_LOCAL_INDEX_ACCESS = ToolAnnotations(
    # Opening a missing Chroma collection or fetching FastEmbed weights can write
    # local cache state even though indexed schema contents are only read.
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=True,
    # FastEmbed may fetch its configured model on first use when no local copy exists.
    openWorldHint=True,
)


@mcp.tool(annotations=_LOCAL_INDEX_ACCESS)
def list_tables() -> str:
    """List all tables currently indexed from the database schema."""
    tables = list_all_tables()
    return "\n".join(tables) if tables else "لا توجد جداول مفهرسة، شغّل scripts/index_schema.py أولاً."


@mcp.tool(annotations=_LOCAL_INDEX_ACCESS)
def search_schema(query: str, k: int = 5) -> str:
    """Semantic search over the DB schema; returns the most relevant table definitions for a natural-language question."""
    return _search_schema(query, k=k)


@mcp.tool(annotations=_LOCAL_INDEX_ACCESS)
def get_table_schema(table_name: str) -> str:
    """Get the full column/PK/FK definition of one table (format: schema.table)."""
    return _get_table_schema(table_name)


@mcp.tool(annotations=ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=True,
))
def execute_sql(query: str) -> str:
    """Execute a READ-ONLY SQL SELECT query and return the rows as JSON. Rejects any non-SELECT statement."""
    if not is_safe_select(query):
        return "ERROR: مسموح فقط باستعلامات SELECT / CTE للقراءة فقط."
    try:
        columns, rows = run_query(query)
        return json.dumps({"columns": columns, "rows": rows}, default=str)
    except Exception:  # noqa: BLE001
        # All driver/configuration errors can contain connection details or credentials.
        return "ERROR: تعذّر تنفيذ الاستعلام بسبب خطأ في قاعدة البيانات."


if __name__ == "__main__":
    mcp.run(transport="stdio")
