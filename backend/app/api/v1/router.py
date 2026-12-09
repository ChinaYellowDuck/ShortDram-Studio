"""API v1 路由器聚合。"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import assets, canvas, health, projects, providers

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(projects.router)
api_router.include_router(canvas.router)
api_router.include_router(providers.router)
api_router.include_router(assets.router)

__all__ = ["api_router"]
