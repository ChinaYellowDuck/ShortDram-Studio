"""资产库 Schema。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel

AssetType = Literal["character", "scene", "prop", "audio"]


class AssetBase(BaseModel):
    asset_type: AssetType
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    visual_anchor: str | None = Field(default=None, max_length=4000)
    file_url: str | None = Field(default=None, max_length=1024)
    thumbnail_url: str | None = Field(default=None, max_length=1024)
    extra: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("资产名称不能为空")
        return cleaned


class AssetCreate(AssetBase):
    """新建资产。"""

    project_id: str | None = Field(default=None, description="为空表示全局资产")


class AssetUpdate(BaseModel):
    """更新资产（字段均可选）。"""

    asset_type: AssetType | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    visual_anchor: str | None = Field(default=None, max_length=4000)
    file_url: str | None = Field(default=None, max_length=1024)
    thumbnail_url: str | None = Field(default=None, max_length=1024)
    extra: dict[str, Any] | None = None


class AssetRead(ORMModel):
    """资产详情。"""

    id: str
    project_id: str | None = None
    asset_type: str
    name: str
    description: str | None = None
    visual_anchor: str | None = None
    file_url: str | None = None
    thumbnail_url: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class AssetUploadResponse(BaseModel):
    """文件上传结果。"""

    file_url: str = Field(description="`/media/...` 访问地址")
    relative_path: str = Field(description="相对上传根目录的路径")
    filename: str = Field(description="清洗后的文件名")
    content_type: str | None = None
    size: int = Field(description="字节数")
    asset: AssetRead | None = Field(default=None, description="同时创建的资产记录")
