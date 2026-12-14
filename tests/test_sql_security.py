import pytest
from sqlalchemy import create_engine

from text2sql.db import connection


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "select 'drop; update' as safe_text;",
        "/* generated query */ WITH value_cte AS (SELECT 1 AS value) SELECT value FROM value_cte",
        "SELECT [Order] FROM [Sales].[Orders] -- harmless trailing comment",
    ],
)
def test_permitted_select_queries(sql):
    assert connection.is_safe_select(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO t VALUES (1)",
        "UPDATE t SET value = 1",
        "DELETE FROM t",
        "DROP TABLE t",
        "ALTER TABLE t ADD value int",
        "CREATE TABLE t (value int)",
        "TRUNCATE TABLE t",
        "MERGE INTO t USING s ON 1=1 WHEN MATCHED THEN DELETE",
        "EXEC xp_cmdshell 'whoami'",
        "SELECT 1 INTO new_table",
        "SELECT 1; DROP TABLE t",
        "-- comment\nDROP TABLE t",
        "/* comment */ UPDATE t SET value = 1",
        "WITH changed AS (DELETE FROM t OUTPUT deleted.id) SELECT id FROM changed",
        "SELECT * FROM OPENROWSET(BULK 'secret.txt', SINGLE_CLOB) AS data",
        "SELECT * FROM OPENQUERY(RemoteServer, 'SELECT 1')",
        "SELECT * FROM OPENDATASOURCE('SQLNCLI', 'Data Source=RemoteServer').db.schema.table_name",
        "SELECT * FROM [RemoteServer].[OtherDatabase].[dbo].[Customers]",
        "SELECT NEXT VALUE FOR dbo.OrderSequence",
        "SELECT FROM",
        "",
        None,
    ],
)
def test_rejects_mutation_stacked_external_or_invalid_sql(sql):
    assert not connection.is_safe_select(sql)


def test_run_query_returns_rows_and_applies_row_limit(monkeypatch):
    monkeypatch.setattr(connection, "_engine", create_engine("sqlite:///:memory:"))

    columns, rows = connection.run_query("SELECT 1 AS value UNION ALL SELECT 2", max_rows=1)

    assert columns == ["value"]
    assert rows == [{"value": 1}]


def test_run_query_rejects_invalid_input_before_connecting(monkeypatch):
    def fail_if_called():
        pytest.fail("database connection should not be opened")

    monkeypatch.setattr(connection, "get_engine", fail_if_called)
    with pytest.raises(ValueError, match="SELECT"):
        connection.run_query("SELECT 1; DELETE FROM t")


def test_run_query_reports_database_errors_to_internal_caller(monkeypatch):
    class BrokenConnection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, *_args):
            raise RuntimeError("driver details should be hidden at the MCP boundary")

    class BrokenEngine:
        def connect(self):
            return BrokenConnection()

    monkeypatch.setattr(connection, "get_engine", lambda: BrokenEngine())
    with pytest.raises(RuntimeError, match="driver details"):
        connection.run_query("SELECT 1")
