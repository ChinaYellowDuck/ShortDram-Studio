"""健康检查路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.config import settings
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="健康检查")
def health_check(db: Session = Depends(get_session)) -> HealthResponse:
    """返回服务与数据库连通性状态。"""
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:  # pragma: no cover - 仅在数据库不可用时触发
        database = "error"
    return HealthResponse(
        status="ok" if database == "ok" else "degraded",
        app_name=settings.app_name,
        app_version=settings.app_version,
        environment=settings.app_env,
        database=database,
    )
