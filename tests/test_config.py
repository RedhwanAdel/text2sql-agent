import pytest
from urllib.parse import unquote_plus

from text2sql.config import Settings
from text2sql.llm import get_llm


def test_missing_database_configuration_fails_without_exposing_values(monkeypatch):
    monkeypatch.delenv("DB_CONNECTION_STRING", raising=False)
    config = Settings(db_name="", db_user="", db_password="")

    with pytest.raises(ValueError) as exc_info:
        _ = config.db_connection_string

    message = str(exc_info.value)
    assert "DB_NAME" in message and "DB_USER" in message and "DB_PASSWORD" in message
    assert "secret" not in message


def test_sqlite_override_remains_supported(monkeypatch):
    monkeypatch.setenv("DB_CONNECTION_STRING", "sqlite:///./sample.db")
    assert Settings().db_connection_string == "sqlite:///./sample.db"


def test_invalid_database_timeout_fails_safely(monkeypatch):
    with pytest.raises(ValueError, match="DB_CONNECT_TIMEOUT") as exc_info:
        Settings(db_name="db", db_user="user", db_password="secret", db_connect_timeout=0)
    assert "secret" not in str(exc_info.value)


def test_non_integer_configuration_is_rejected_without_echoing_value(monkeypatch):
    monkeypatch.setenv("DB_CONNECT_TIMEOUT", "not-an-integer-secret")

    with pytest.raises(ValueError, match="DB_CONNECT_TIMEOUT") as exc_info:
        Settings()

    assert "not-an-integer-secret" not in str(exc_info.value)


def test_settings_repr_does_not_include_secrets(monkeypatch):
    config = Settings(
        openrouter_api_key="api-secret",
        db_password="db-secret",
        db_connection_string_override="sqlite:///private-secret.db",
    )

    representation = repr(config)
    assert "api-secret" not in representation
    assert "db-secret" not in representation
    assert "private-secret" not in representation


@pytest.mark.parametrize("field", ["max_reflection_iterations", "max_tool_calls"])
def test_iteration_and_tool_limits_must_be_positive(field):
    with pytest.raises(ValueError):
        Settings(**{field: 0})


def test_mssql_connection_uses_encryption_and_validates_certificate(monkeypatch):
    monkeypatch.delenv("DB_CONNECTION_STRING", raising=False)
    config = Settings(db_name="db", db_user="reader", db_password="secret")

    url = config.db_connection_string
    connection_string = unquote_plus(url.split("odbc_connect=", 1)[1])

    assert "Encrypt=yes" in connection_string
    assert "TrustServerCertificate=no" in connection_string
    assert "PWD=secret" in connection_string
    assert "PWD%3Dsecret" in url


def test_missing_openrouter_key_fails_before_client_creation(monkeypatch):
    from text2sql import llm

    monkeypatch.setattr(llm.settings, "openrouter_api_key", "")
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        get_llm()
