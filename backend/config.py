"""Application configuration for IncidentIQ Real-World Monitoring & Remediation."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime settings for IncidentIQ Real."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "IncidentIQ Real"
    app_version: str = "1.0.0"

    # Groq LLM
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_model: str = "qwen/qwen3-32b"
    groq_timeout_seconds: float = 25.0

    # Hindsight Memory
    hindsight_url: str = "https://api.hindsight.ai"
    hindsight_api_key: str = ""
    hindsight_bank_id: str = "incidentiq-real"
    hindsight_timeout_seconds: float = 20.0

    # Database & Server
    sqlite_db_path: str = str(BASE_DIR / "data" / "incidentiq_real.db")
    api_host: str = "127.0.0.1"
    api_port: int = 8010
    cors_origins: str = "http://localhost:5174,http://127.0.0.1:5174"

    # Real Target Monitoring & Allowlisted Actions
    target_service_url: str = "http://127.0.0.1:9001"
    allowlisted_webhook_hosts: str = "127.0.0.1,localhost"
    allowed_log_dirs: str = str(BASE_DIR / "logs")
    monitor_poll_seconds: int = 15

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowlisted_hosts_set(self) -> set[str]:
        return {h.strip().lower() for h in self.allowlisted_webhook_hosts.split(",") if h.strip()}

    @property
    def allowed_log_dir_paths(self) -> list[Path]:
        paths: list[Path] = []
        for raw in self.allowed_log_dirs.split(","):
            item = raw.strip()
            if not item:
                continue
            p = Path(item)
            if not p.is_absolute():
                p = (BASE_DIR / p).resolve()
            else:
                p = p.resolve()
            paths.append(p)
        return paths

    @property
    def hindsight_is_local(self) -> bool:
        lowered = self.hindsight_url.lower()
        return "localhost" in lowered or "127.0.0.1" in lowered or "0.0.0.0" in lowered


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
