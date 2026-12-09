"""多模态模型配置 Schema。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel

ProviderCategory = Literal["text", "image", "video", "audio"]

BUILTIN_MOCK_PROVIDER = "mock"


class ProviderConfigBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: ProviderCategory
    provider: str = Field(default=BUILTIN_MOCK_PROVIDER, min_length=1, max_length=40)
    model_name: str | None = Field(default=None, max_length=120)
    base_url: str | None = Field(default=None, max_length=512)
    is_default: bool = False
    enabled: bool = True
    extra: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "provider")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("该字段不能为空")
        return cleaned


class ProviderConfigCreate(ProviderConfigBase):
    """新建模型配置。

    `api_key` 传明文，服务层负责 Fernet 加密后落盘。
    """

    api_key: str | None = Field(default=None, description="明文 API Key，落库前加密")


class ProviderConfigUpdate(BaseModel):
    """更新模型配置（字段均可选）。"""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: ProviderCategory | None = None
    provider: str | None = Field(default=None, min_length=1, max_length=40)
    model_name: str | None = Field(default=None, max_length=120)
    base_url: str | None = Field(default=None, max_length=512)
    api_key: str | None = Field(default=None, description="传 null 表示清除，传明文表示更新")
    is_default: bool | None = None
    enabled: bool | None = None
    extra: dict[str, Any] | None = None


class ProviderConfigRead(ORMModel):
    """模型配置详情（API Key 永远脱敏）。"""

    id: str
    name: str
    category: str
    provider: str
    model_name: str | None = None
    base_url: str | None = None
    api_key_masked: str = Field(default="", description="脱敏后的 API Key")
    has_api_key: bool = False
    is_default: bool
    enabled: bool
    extra: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ProviderCatalogItem(BaseModel):
    """内置供应商目录项（供前端下拉）。"""

    provider: str
    label: str
    categories: list[ProviderCategory]
    requires_api_key: bool
    default_base_url: str | None = None
    description: str


class ProviderCatalogResponse(BaseModel):
    """内置供应商目录。"""

    items: list[ProviderCatalogItem]
