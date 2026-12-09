"""模型基类与公共字段。

使用 SQLAlchemy 2.x 声明式风格（`DeclarativeBase` + `Mapped`），
主键统一为 36 位 UUID 字符串，保证 SQLite 与 PostgreSQL 行为一致。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """返回带 UTC 时区的当前时间。"""
    return datetime.now(UTC)


def new_id() -> str:
    """生成 36 位 UUID 字符串主键。"""
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    """全部 ORM 模型的声明式基类。"""


class UUIDPrimaryKeyMixin:
    """字符串 UUID 主键。"""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)


class TimestampMixin:
    """创建/更新时间戳。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
