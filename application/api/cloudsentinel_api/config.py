from fastapi import Request
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLOUDSENTINEL_", extra="ignore")

    database_url: str = "sqlite:///./cloudsentinel.db"
    source_api_keys: dict[str, SecretStr] = Field(default_factory=dict)
    operator_api_keys: dict[str, SecretStr] = Field(default_factory=dict)
    operator_roles: dict[str, list[str]] = Field(default_factory=dict)
    ingestion_rate_limit_per_window: int = Field(default=1000, ge=1)
    rate_limit_window_seconds: int = Field(default=60, ge=1)
    pubsub_project_id: str | None = None
    pubsub_topic_id: str = "commerce-events"
    publisher_batch_size: int = 100
    publisher_lease_seconds: int = 60
    publisher_max_attempts: int = 10
    publisher_poll_seconds: float = 1.0


def get_settings(request: Request) -> Settings:
    return request.app.state.settings
