"""多模态模型配置 API 路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.schemas.common import MessageResponse
from app.schemas.provider_config import (
    ProviderCatalogItem,
    ProviderCatalogResponse,
    ProviderConfigCreate,
    ProviderConfigRead,
    ProviderConfigUpdate,
)
from app.services.provider_config_service import PROVIDER_CATALOG, ProviderConfigService

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("/catalog", response_model=ProviderCatalogResponse, summary="内置供应商目录")
def get_catalog() -> ProviderCatalogResponse:
    return ProviderCatalogResponse(
        items=[ProviderCatalogItem(**item) for item in PROVIDER_CATALOG]
    )


@router.get("", response_model=list[ProviderConfigRead], summary="模型配置列表")
def list_configs(
    category: str | None = Query(default=None, description="text/image/video/audio"),
    db: Session = Depends(get_session),
) -> list[ProviderConfigRead]:
    service = ProviderConfigService(db)
    configs = service.list_configs(category=category)
    return [ProviderConfigRead(**service.to_read_payload(c)) for c in configs]


@router.post(
    "",
    response_model=ProviderConfigRead,
    status_code=status.HTTP_201_CREATED,
    summary="新建模型配置",
)
def create_config(
    payload: ProviderConfigCreate, db: Session = Depends(get_session)
) -> ProviderConfigRead:
    service = ProviderConfigService(db)
    config = service.create_config(**payload.model_dump())
    return ProviderConfigRead(**service.to_read_payload(config))


@router.post("/seed-mock", response_model=list[ProviderConfigRead], summary="初始化 mock 默认配置")
def seed_mock_defaults(db: Session = Depends(get_session)) -> list[ProviderConfigRead]:
    service = ProviderConfigService(db)
    service.ensure_mock_defaults()
    configs = service.list_configs()
    return [ProviderConfigRead(**service.to_read_payload(c)) for c in configs]


@router.get("/{config_id}", response_model=ProviderConfigRead, summary="模型配置详情")
def get_config(config_id: str, db: Session = Depends(get_session)) -> ProviderConfigRead:
    service = ProviderConfigService(db)
    return ProviderConfigRead(**service.to_read_payload(service.get_config(config_id)))


@router.patch("/{config_id}", response_model=ProviderConfigRead, summary="更新模型配置")
def update_config(
    config_id: str, payload: ProviderConfigUpdate, db: Session = Depends(get_session)
) -> ProviderConfigRead:
    service = ProviderConfigService(db)
    config = service.update_config(config_id, payload.model_dump(exclude_unset=True))
    return ProviderConfigRead(**service.to_read_payload(config))


@router.post("/{config_id}/default", response_model=ProviderConfigRead, summary="设为默认")
def set_default(config_id: str, db: Session = Depends(get_session)) -> ProviderConfigRead:
    service = ProviderConfigService(db)
    return ProviderConfigRead(**service.to_read_payload(service.set_default(config_id)))


@router.delete("/{config_id}", response_model=MessageResponse, summary="删除模型配置")
def delete_config(config_id: str, db: Session = Depends(get_session)) -> MessageResponse:
    ProviderConfigService(db).delete_config(config_id)
    return MessageResponse(message="模型配置已删除")
