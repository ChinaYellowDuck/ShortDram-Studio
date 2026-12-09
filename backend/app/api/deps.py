"""API 依赖注入（数据库会话、存储服务等）。"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.services.storage_service import StorageService, get_storage_service


def get_session() -> Iterator[Session]:
    """请求级同步数据库会话依赖。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_storage() -> StorageService:
    """存储服务依赖（便于测试覆盖 root 目录）。"""
    return get_storage_service()


__all__ = ["get_session", "get_storage"]
