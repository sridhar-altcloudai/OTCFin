"""Application configuration loaded from environment variables."""

from __future__ import annotations

from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed runtime configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App metadata
    app_name: str = "OTCFin — Data Quality Triage"
    app_version: str = "0.1.0"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"

    # Storage paths
    template_path: str = "templates/reference/otcfin_reference_template.xlsx"
    upload_dir: str = "uploads"
    reports_dir: str = "reports"
    database_path: str = "data/triage.db"

    # Upload & validation limits
    max_upload_size_mb: int = Field(default=100, ge=1, le=2048)
    max_sample_findings: int = Field(default=200, ge=10, le=5000)
    max_masked_samples_per_column: int = Field(default=5, ge=1, le=20)
    duplicate_memory_threshold: int = Field(default=100_000, ge=1000)
    max_uncompressed_ratio: int = Field(default=100, ge=10)
    max_uncompressed_bytes: int = Field(default=1024 * 1024 * 1024, ge=10 * 1024 * 1024)
    retention_days: int = Field(default=7, ge=1)
    progress_log_interval: int = Field(default=10_000, ge=100)

    # AI provider settings (all optional; app works without AI)
    ai_enabled: bool = False
    ai_provider: str = ""
    ai_api_key: str = ""
    ai_model: str = ""
    ai_base_url: str = ""
    ai_timeout_seconds: int = Field(default=30, ge=5, le=180)

    def resolve_path(self, value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @property
    def resolved_template_path(self) -> Path:
        return self.resolve_path(self.template_path)

    @property
    def resolved_upload_dir(self) -> Path:
        return self.resolve_path(self.upload_dir)

    @property
    def resolved_reports_dir(self) -> Path:
        return self.resolve_path(self.reports_dir)

    @property
    def resolved_database_path(self) -> Path:
        return self.resolve_path(self.database_path)

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def ai_configured(self) -> bool:
        return bool(
            self.ai_enabled
            and self.ai_provider.strip()
            and self.ai_api_key.strip()
            and self.ai_model.strip()
        )


def get_settings() -> Settings:
    """Create settings instance from current environment."""
    return Settings()
