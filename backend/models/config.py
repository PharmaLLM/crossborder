import os
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    app_name: str = "CrossBorder API"
    app_version: str = "0.1.0"
    debug: bool = False

    # LLM Configuration (NVIDIA API)
    llm_api_url: str = Field(
        default="https://integrate.api.nvidia.com/v1/chat/completions",
        alias="LLM_API_URL",
    )
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_model: str = Field(
        default="nvidia/nemotron-3-super-120b-a12b",
        alias="LLM_MODEL",
    )
    llm_temperature: float = Field(default=0.7, alias="LLM_TEMPERATURE")
    llm_max_tokens: int = Field(default=4096, alias="LLM_MAX_TOKENS")
    llm_model_fast: str = Field(default="", alias="LLM_MODEL_FAST")
    llm_model_deep: str = Field(default="", alias="LLM_MODEL_DEEP")

    # Database
    db_path: str = Field(default="./data/crossagent.db", alias="DB_PATH")
    vec_db_path: str = Field(default="./data/crossagent_vec.db", alias="VEC_DB_PATH")

    # CORS
    cors_origins: list[str] = ["http://localhost:5173"]

    # Scraper Configuration
    scraper_enabled: bool = Field(default=False, alias="SCRAPER_ENABLED")
    scraper_enabled_on_startup: bool = Field(default=False, alias="SCRAPER_ENABLED_ON_STARTUP")
    scraper_product_urls: list[str] = Field(default_factory=list, alias="SCRAPER_PRODUCT_URLS")
    scraper_interval_minutes: int = Field(default=60, alias="SCRAPER_INTERVAL_MINUTES")
    scraper_strategy: str = Field(default="auto", alias="SCRAPER_STRATEGY")
    scraper_concurrency: int = Field(default=5, alias="SCRAPER_CONCURRENCY")
    scraper_timeout: int = Field(default=30000, alias="SCRAPER_TIMEOUT")
    scraper_stealth: bool = Field(default=True, alias="SCRAPER_STEALTH")
    scraper_proxy_enabled: bool = Field(default=False, alias="SCRAPER_PROXY_ENABLED")
    scraper_cache_enabled: bool = Field(default=False, alias="SCRAPER_CACHE_ENABLED")

    # Crawl4AI Configuration
    crawl4ai_browser_type: str = Field(default="undetected", alias="CRAWL4AI_BROWSER_TYPE")
    crawl4ai_word_threshold: int = Field(default=10, alias="CRAWL4AI_WORD_THRESHOLD")

    # Crawlee Configuration
    crawlee_max_requests: int = Field(default=500, alias="CRAWLEE_MAX_REQUESTS")
    crawlee_autoscaling: bool = Field(default=True, alias="CRAWLEE_AUTOSCALING")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
