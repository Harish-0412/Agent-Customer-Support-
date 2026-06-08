from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "PS-04 Voice Ingestion Layer"
    app_env: str = "local"
    host: str = "127.0.0.1"
    port: int = 8000
    max_audio_chunk_bytes: int = 262_144
    max_event_history: int = 50
    mock_response_token_delay_seconds: float = 0.02

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache
def get_settings() -> Settings:
    return Settings()
