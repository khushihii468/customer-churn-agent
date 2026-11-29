from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

REPO_ROOT = Path(__file__).resolve().parents[5]


class Settings(BaseSettings):
    project_name: str = Field(default="RetailIQ API")
    environment: str = Field(default="development")
    api_v1_prefix: str = Field(default="/api/v1")
    cors_allowed_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
    log_level: str = Field(default="INFO")
    db_echo: bool = Field(default=False)
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="retailiq")
    postgres_user: str = Field(default="retailiq_user")
    postgres_password: str | None = None
    postgres_password_file: Path | None = None

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def database_url(self) -> URL:
        password = self.postgres_password
        if self.postgres_password_file is not None:
            password = self.postgres_password_file.read_text(encoding="utf-8").rstrip("\r\n")
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def cors_allowed_origins_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_allowed_origins.split(",")
            if origin.strip()
        ]

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
