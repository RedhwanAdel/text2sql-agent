import os
import urllib.parse
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Settings:
    openrouter_api_key: str = os.getenv("OPENROUTER_API_KEY", "")
    openrouter_base_url: str = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    openrouter_model: str = os.getenv("OPENROUTER_MODEL", "openai/gpt-5-mini")
    app_url: str = os.getenv("APP_URL", "http://localhost:8501")

    db_driver: str = os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server")
    db_server: str = os.getenv("DB_SERVER", r"(localdb)\MSSQLLocalDB")
    db_name: str = os.getenv("DB_NAME", "")
    db_user: str = os.getenv("DB_USER", "")
    db_password: str = os.getenv("DB_PASSWORD", "")
    db_connect_timeout: int = int(os.getenv("DB_CONNECT_TIMEOUT", "10"))

    schema_cache_path: str = os.getenv("SCHEMA_CACHE_PATH", "schema_cache.json")
    chroma_persist_dir: str = os.getenv("CHROMA_PERSIST_DIR", "./chroma_index")
    max_reflection_iterations: int = int(os.getenv("MAX_REFLECTION_ITERATIONS", "4"))
    max_tool_calls: int = int(os.getenv("MAX_TOOL_CALLS", "4"))

    @property
    def db_connection_string(self) -> str:
        # يسمح بتجاوز كل شيء واستخدام sqlite للتجربة السريعة
        override = os.getenv("DB_CONNECTION_STRING")
        if override:
            return override
        odbc = (
            f"DRIVER={{{self.db_driver}}};SERVER={self.db_server};DATABASE={self.db_name};"
            f"UID={self.db_user};PWD={self.db_password};"
            f"Connection Timeout={self.db_connect_timeout};TrustServerCertificate=yes;"
        )
        return "mssql+pyodbc:///?odbc_connect=" + urllib.parse.quote_plus(odbc)


settings = Settings()
