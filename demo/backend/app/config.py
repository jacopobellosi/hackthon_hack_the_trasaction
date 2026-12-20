from __future__ import annotations

from functools import cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    # LLM (OpenRouter, free models). Comma-separated list = fallback order on 429/5xx.
    openrouter_api_key: str | None = None
    openrouter_models: str = (
        "nvidia/nemotron-3.5-super-vl:free,z-ai/glm-5.3:free,google/gemma-4-31b-it:free,nvidia/nemotron-3.5-lightning:free"
    )
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # Web search for agentic checks
    tavily_api_key: str | None = None

    # Blacklists
    google_safe_browsing_key: str | None = None
    urlhaus_auth_key: str | None = None

    # Open Bank Project sandbox (Verification of Payee). Unset -> local mock.
    obp_base_url: str = "https://apisandbox.openbankproject.com"
    obp_username: str | None = None
    obp_password: str | None = None
    obp_consumer_key: str | None = None

    # Runtime
    check_timeout_s: float = 25.0  # deterministic checks
    agentic_check_timeout_s: float | None = None  # None/0 = no timeout for agentic checks
    http_timeout_s: float = 10.0
    llm_timeout_s: float = 90.0  # per OpenRouter call
    llm_max_concurrency: int = 2  # simultaneous LLM calls per process (provider rate limits)

    # Retries for OpenRouter and Tavily (429/5xx/network errors/timeouts)
    retry_attempts: int = 3  # tries per model / per search (1 = no retry)
    retry_backoff_s: float = 1.0  # first wait, doubled each retry, plus jitter
    retry_max_wait_s: float = 10.0  # cap for backoff and Retry-After
    # Scan cache (app/core/cache.py): replay a recent scan, reuse old results when a check errors.
    scan_cache_dir: str | None = ".cache/scans"  # empty = no cache
    scan_cache_ttl_s: float = 86400.0  # replay window; 0 = never replay, fallback only
    cache_replay_delay_s: float = 0.15  # pause between replayed check events (looks live)

    cors_origins: str = "http://localhost:5173"

    # Agent API (/agent): how long a request waits for the scan before returning a
    # partial report, and the public URL used in llms.txt (default: the request's host).
    agent_wait_s: float = 50.0
    public_base_url: str | None = None

    @property
    def model_list(self) -> list[str]:
        return [m.strip() for m in self.openrouter_models.split(",") if m.strip()]


@cache
def get_settings() -> Settings:
    return Settings()
