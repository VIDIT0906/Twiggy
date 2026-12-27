from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "twiggy"
    travel_speed_kmph: float = 25.0
    confirmation_ttl_seconds: int = 300
    token_ttl_days: int = 30
    high_value_threshold: int = 2000
    enforce_open_hours: bool = True
    # ISO timestamp with offset. Only affects opening-hour checks (used by evals).
    business_clock: str | None = None
    # Order simulator: >1 makes orders progress faster than real time.
    sim_speed: float = 1.0
    # Any OpenAI-compatible endpoint with tool calling (Gemini by default, Groq also works).
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_api_key: str = ""
    llm_model: str = "gemini-3.5-flash-lite"


@lru_cache
def get_settings() -> Settings:
    return Settings()
