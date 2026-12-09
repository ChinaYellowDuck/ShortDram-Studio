"""通用 Schema：基类、分页、健康检查与错误响应。"""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ORMModel(BaseModel):
    """可从 ORM 对象直接构造的基类。"""

    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    """通用消息响应。"""

    message: str = Field(default="ok", description="提示信息")


class ErrorResponse(BaseModel):
    """统一错误响应体（由 DomainError 全局处理器输出）。"""

    code: str = Field(description="错误码")
    message: str = Field(description="错误描述")
    details: dict[str, Any] | None = Field(default=None, description="附加信息")


class HealthResponse(BaseModel):
    """健康检查响应。"""

    status: str = Field(default="ok")
    app_name: str
    app_version: str
    environment: str
    database: str


class PageMeta(BaseModel):
    """分页元信息。"""

    total: int = Field(description="总条数")
    limit: int = Field(description="每页条数")
    offset: int = Field(description="偏移量")


class PageResponse(BaseModel, Generic[T]):
    """分页响应封装。"""

    items: list[T]
    meta: PageMeta
