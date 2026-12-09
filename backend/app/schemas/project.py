"""项目相关 Schema。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel


class Viewport(BaseModel):
    """画布视口。"""

    x: float = 0.0
    y: float = 0.0
    zoom: float = Field(default=1.0, gt=0, le=4)


class ProjectBase(BaseModel):
    name: str = Field(min_length=1, max_length=200, description="项目名称")
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("项目名称不能为空")
        return cleaned


class ProjectCreate(ProjectBase):
    """新建项目。"""

    cover_url: str | None = Field(default=None, max_length=1024)
    viewport: Viewport | None = None


class ProjectUpdate(BaseModel):
    """更新项目（字段均可选）。"""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    cover_url: str | None = Field(default=None, max_length=1024)
    viewport: Viewport | None = None
    settings: dict[str, Any] | None = None
    sort_order: int | None = None

    @field_validator("name")
    @classmethod
    def _strip_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("项目名称不能为空")
        return cleaned


class ProjectRead(ORMModel):
    """项目详情。"""

    id: str
    name: str
    description: str | None = None
    cover_url: str | None = None
    viewport: dict[str, Any] = Field(default_factory=dict)
    settings: dict[str, Any] = Field(default_factory=dict)
    sort_order: int = 0
    created_at: datetime
    updated_at: datetime


class ProjectListItem(ProjectRead):
    """项目大厅列表项（附带统计）。"""

    node_count: int = 0
    edge_count: int = 0
    asset_count: int = 0
