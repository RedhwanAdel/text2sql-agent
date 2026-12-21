import sqlglot
from sqlglot import exp
from sqlalchemy import create_engine, text

from ..config import settings

_engine = None

_READ_ONLY_ROOTS = (exp.Query,)
_EXTERNAL_ROWSETS = {"openrowset", "opendatasource", "openquery"}


def get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(settings.db_connection_string, pool_pre_ping=True)
    return _engine


def is_safe_select(sql: str) -> bool:
    if not isinstance(sql, str) or not sql.strip():
        return False
    try:
        statements = [statement for statement in sqlglot.parse(sql, read="tsql") if statement is not None]
    except (sqlglot.errors.SqlglotError, ValueError):
        return False
    if len(statements) != 1 or not isinstance(statements[0], _READ_ONLY_ROOTS):
        return False

    statement = statements[0]
    # SELECT INTO mutates the database. Also reject remote/provider rowsets to keep
    # queries confined to the configured database and avoid external data access.
    if statement.args.get("into") is not None:
        return False
    for node in statement.walk():
        if isinstance(node, (exp.DML, exp.DDL, exp.Command)):
            return False
        if isinstance(node, exp.NextValueFor):
            # SQL Server advances a sequence even though the outer statement is SELECT.
            return False
        if isinstance(node, exp.Anonymous) and node.name.lower() in _EXTERNAL_ROWSETS:
            # SQLGlot represents OPENQUERY/OPENDATASOURCE as anonymous functions.
            return False
        if isinstance(node, exp.Into):
            return False
        if isinstance(node, exp.Table):
            if node.name.lower() in _EXTERNAL_ROWSETS or node.catalog:
                # Reject external rowsets and server/database-qualified tables.
                return False
    return True


def run_query(sql: str, max_rows: int = 200):
    if not is_safe_select(sql):
        raise ValueError("مسموح فقط باستعلامات SELECT / CTE للقراءة فقط.")
    if not isinstance(max_rows, int) or max_rows < 1:
        raise ValueError("max_rows must be a positive integer.")
    engine = get_engine()
    with engine.connect() as conn:
        result = conn.execute(text(sql))
        columns = list(result.keys())
        rows = [dict(zip(columns, r)) for r in result.fetchmany(max_rows)]
    return columns, rows
