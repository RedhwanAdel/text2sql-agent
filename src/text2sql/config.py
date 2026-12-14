import os
import urllib.parse
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        raise ValueError(f"{name} must be an integer.") from None


@dataclass
class Settings:
    openrouter_api_key: str = field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY", ""), repr=False)
    openrouter_base_url: str = field(
        default_factory=lambda: os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    )
    openrouter_model: str = field(default_factory=lambda: os.getenv("OPENROUTER_MODEL", "openai/gpt-5-mini"))
    app_url: str = field(default_factory=lambda: os.getenv("APP_URL", "http://localhost:8501"))

    db_driver: str = field(default_factory=lambda: os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server"))
    db_server: str = field(default_factory=lambda: os.getenv("DB_SERVER", r"(localdb)\MSSQLLocalDB"))
    db_name: str = field(default_factory=lambda: os.getenv("DB_NAME", ""))
    db_user: str = field(default_factory=lambda: os.getenv("DB_USER", ""))
    db_password: str = field(default_factory=lambda: os.getenv("DB_PASSWORD", ""), repr=False)
    db_connection_string_override: str = field(
        default_factory=lambda: os.getenv("DB_CONNECTION_STRING", "").strip(),
        repr=False,
    )
    db_connect_timeout: int = field(default_factory=lambda: _env_int("DB_CONNECT_TIMEOUT", 10))

    schema_cache_path: str = field(default_factory=lambda: os.getenv("SCHEMA_CACHE_PATH", "schema_cache.json"))
    chroma_persist_dir: str = field(default_factory=lambda: os.getenv("CHROMA_PERSIST_DIR", "./chroma_index"))
    max_reflection_iterations: int = field(default_factory=lambda: _env_int("MAX_REFLECTION_ITERATIONS", 4))
    max_tool_calls: int = field(default_factory=lambda: _env_int("MAX_TOOL_CALLS", 4))

    def __post_init__(self) -> None:
        if self.db_connect_timeout <= 0:
            raise ValueError("DB_CONNECT_TIMEOUT must be a positive integer.")
        if self.max_reflection_iterations < 1:
            raise ValueError("MAX_REFLECTION_ITERATIONS must be a positive integer.")
        if self.max_tool_calls < 1:
            raise ValueError("MAX_TOOL_CALLS must be a positive integer.")

    @property
    def db_connection_string(self) -> str:
        # يسمح بتجاوز كل شيء واستخدام sqlite للتجربة السريعة
        override = self.db_connection_string_override
        if override:
            return override
        required = {
            "DB_NAME": self.db_name,
            "DB_USER": self.db_user,
            "DB_PASSWORD": self.db_password,
        }
        missing = [key for key, value in required.items() if not value]
        if missing:
            raise ValueError("إعدادات قاعدة البيانات المطلوبة غير محددة: " + ", ".join(missing))
        odbc = (
            f"DRIVER={{{self.db_driver}}};SERVER={self.db_server};DATABASE={self.db_name};"
            f"UID={self.db_user};PWD={self.db_password};"
            f"Connection Timeout={self.db_connect_timeout};Encrypt=yes;TrustServerCertificate=no;"
        )
        return "mssql+pyodbc:///?odbc_connect=" + urllib.parse.quote_plus(odbc)


settings = Settings()
