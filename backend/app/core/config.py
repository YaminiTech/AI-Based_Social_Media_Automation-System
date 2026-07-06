import json
# Reload trigger comment: Phase 2 database reset.
from typing import List, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "AI Chat Platform Foundation"
    API_V1_STR: str = "/api"

    # OpenAI configuration
    OPENAI_API_KEY: str = ""

    # Database connection URL (Default to local SQLite if not configured)
    DATABASE_URL: str = "sqlite+aiosqlite:///./chatbot.db"

    # Redis configuration
    REDIS_URL: str = "redis://127.0.0.1:6379"

    # CORS configuration
    CORS_ORIGINS: Union[List[str], str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                return json.loads(v)
            return [i.strip() for i in v.split(",") if i.strip()]
        return v

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


settings = Settings()
