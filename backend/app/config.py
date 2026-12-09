"""应用配置（Pydantic Settings）。

所有配置项均可通过环境变量或 `backend/.env` 覆盖，默认值保证「零配置即可启动 +
零外部 Key 即可跑通全链路」。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """全局应用配置。"""

    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- 应用 ----
    app_name: str = "ShortDram Studio"
    app_version: str = "1.0.0"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # ---- 数据库 ----
    database_url: str = "sqlite:///./shortdram.db"

    # ---- 安全 ----
    secret_key: str = "shortdram-studio-dev-secret-key-change-me"

    # ---- 存储 ----
    upload_dir: str = "./uploads"
    media_url_prefix: str = "/media"
    max_upload_size_mb: int = Field(default=200, gt=0)

    # ---- CORS ----
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    # ---- 日志 ----
    log_level: str = "INFO"

    # ---- 派生属性 ----
    @field_validator("api_v1_prefix")
    @classmethod
    def _normalize_prefix(cls, value: str) -> str:
        prefix = value.strip()
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return prefix.rstrip("/") or "/api/v1"

    @field_validator("media_url_prefix")
    @classmethod
    def _normalize_media_prefix(cls, value: str) -> str:
        prefix = value.strip()
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return prefix.rstrip("/") or "/media"

    @property
    def upload_path(self) -> Path:
        """上传根目录的绝对路径（相对路径基于 backend/ 解析）。

        统一 `resolve()`：Windows 下短路径（YINGFA~1.SON）与长路径混用会导致
        目录包含判断失效，进而误报「路径穿越」。
        """
        raw = Path(self.upload_dir)
        base = raw if raw.is_absolute() else (BACKEND_DIR / raw)
        return base.expanduser().resolve()

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """返回进程内单例配置。"""
    return Settings()


settings = get_settings()
