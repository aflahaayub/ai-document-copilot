from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Absolute path, so .env is found no matter which folder the app is started from.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    # Supabase
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: SecretStr

    # Postgres (direct connection, used by Alembic)
    database_url: SecretStr

    # OpenAI
    openai_api_key: SecretStr
    openai_embedding_model: str
    openai_embedding_dimensions: int
    # The model that writes answers, e.g. "gpt-6-luna" (docs/plans/step-23-assistant.md).
    openai_chat_model: str

    # Server: comma-separated list, e.g. "http://localhost:5173,https://app.example.com"
    allowed_origins: str

    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
