"""多模态模型配置（provider_configs）。

API Key 一律经 Fernet 加密落盘（`enc:v1:` 前缀），对外响应永远脱敏。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, Boolean, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ProviderConfig(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """一条模型供应商配置。"""

    __tablename__ = "provider_configs"
    __table_args__ = (Index("ix_provider_configs_category", "category"),)

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # text / image / video / audio
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    # mock / openai / anthropic / deepseek / qwen / volcengine / kling / minimax / edge-tts ...
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Fernet 密文，绝不明文返回
    api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    extra: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ProviderConfig id={self.id} {self.category}/{self.provider} {self.name!r}>"
